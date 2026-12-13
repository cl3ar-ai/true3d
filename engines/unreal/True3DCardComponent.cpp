// True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
// True 3D  -  MIT licence
// DRAFT, UNTESTED: written without an Unreal build. Expect small compile fixes.
#include "True3DCardComponent.h"

#include "Dom/JsonObject.h"
#include "Engine/Texture2D.h"
#include "GameFramework/Actor.h"
#include "ImageUtils.h"
#include "Kismet/GameplayStatics.h"
#include "Camera/PlayerCameraManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

UTrue3DCardComponent::UTrue3DCardComponent(const FObjectInitializer& ObjectInitializer) : Super(ObjectInitializer)
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PostUpdateWork;   // after the camera has moved this frame
	SetCollisionEnabled(ECollisionEnabled::NoCollision);
	CastShadow = false;                                   // a card's shadow turns with the camera; off by default
}

void UTrue3DCardComponent::BeginPlay()
{
	Super::BeginPlay();
	FallbackFrame = GetOwner() ? GetOwner()->GetActorTransform() : GetComponentTransform();
	LoadSheet();
}

static FVector2D ReadPair(const TSharedPtr<FJsonObject>& Obj, const TCHAR* Key, FVector2D Default)
{
	const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
	if (Obj->TryGetArrayField(Key, Arr) && Arr->Num() >= 2) { return FVector2D((*Arr)[0]->AsNumber(), (*Arr)[1]->AsNumber()); }
	return Default;
}

bool UTrue3DCardComponent::LoadSheet()
{
	bLoaded = false;
	FString Path = SheetJsonPath;
	if (FPaths::IsRelative(Path)) { Path = FPaths::Combine(FPaths::ProjectContentDir(), Path); }

	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *Path)) { UE_LOG(LogTemp, Warning, TEXT("True3D: cannot read %s"), *Path); return false; }
	TSharedPtr<FJsonObject> Obj;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Obj) || !Obj.IsValid()) { UE_LOG(LogTemp, Warning, TEXT("True3D: bad json %s"), *Path); return false; }

	FString Format;
	if (!Obj->TryGetStringField(TEXT("format"), Format) || Format != TEXT("true3d-sheet")) { UE_LOG(LogTemp, Warning, TEXT("True3D: %s is not a true3d-sheet"), *Path); return false; }

	Sheet = FTrue3DSheetInfo();
	Sheet.Columns = FMath::Max(1, (int32)Obj->GetNumberField(TEXT("columns")));
	Sheet.Rows = FMath::Max(1, (int32)Obj->GetNumberField(TEXT("rows")));
	Sheet.YawStepDegrees = 360.f / Sheet.Columns;   // the json's "yaw_step_degrees" is the same number (360 / columns)
	Sheet.TilePixels = ReadPair(Obj, TEXT("tile"), Sheet.TilePixels);
	Sheet.CardSizeUnits = ReadPair(Obj, TEXT("card_size_units"), Sheet.CardSizeUnits);
	Sheet.CentreInTile = ReadPair(Obj, TEXT("centre_in_tile"), Sheet.CentreInTile);
	Sheet.SphereDiameterUnits = Obj->GetNumberField(TEXT("sphere_diameter_units"));
	Obj->TryGetStringField(TEXT("colour"), Sheet.ColourFile);
	Obj->TryGetStringField(TEXT("depth"), Sheet.DepthFile);
	const TArray<TSharedPtr<FJsonValue>>* El = nullptr;
	if (Obj->TryGetArrayField(TEXT("elevation_degrees"), El)) { for (const TSharedPtr<FJsonValue>& V : *El) { Sheet.ElevationDegrees.Add((float)V->AsNumber()); } }
	if (Sheet.ElevationDegrees.Num() != Sheet.Rows) { UE_LOG(LogTemp, Warning, TEXT("True3D: rows and elevation_degrees disagree in %s"), *Path); return false; }

	// Fallback only: PNGs read at run time are uncompressed and have no mips. Importing them as assets is the better way.
	if (!ColourTexture && !Sheet.ColourFile.IsEmpty())
	{
		ColourTexture = FImageUtils::ImportFileAsTexture2D(FPaths::Combine(FPaths::GetPath(Path), Sheet.ColourFile));
	}

	BuildQuad();

	if (BaseMaterial)
	{
		Mid = UMaterialInstanceDynamic::Create(BaseMaterial, this);
		SetMaterial(0, Mid);
		Mid->SetScalarParameterValue(TEXT("Columns"), Sheet.Columns);
		Mid->SetScalarParameterValue(TEXT("Rows"), Sheet.Rows);
		Mid->SetVectorParameterValue(TEXT("TilePixels"), FLinearColor((float)Sheet.TilePixels.X, (float)Sheet.TilePixels.Y, 0.f, 0.f));
		Mid->SetScalarParameterValue(TEXT("SphereDiameterCm"), Sheet.SphereDiameterUnits * UnitsToCm);
		if (ColourTexture) { Mid->SetTextureParameterValue(TEXT("Sheet"), ColourTexture); }
		if (DepthTexture) { Mid->SetTextureParameterValue(TEXT("SheetDepth"), DepthTexture); }
	}
	bLoaded = true;
	return true;
}

void UTrue3DCardComponent::BuildQuad()
{
	// Component space: +X points at the viewer, +Z is the picture's up, so the picture's right is -Y.
	// (s, t) runs 0..1 from the tile's left and top. The object's centre is the component's origin.
	const float W = Sheet.CardSizeUnits.X * UnitsToCm, H = Sheet.CardSizeUnits.Y * UnitsToCm;
	const float Cx = Sheet.CentreInTile.X, Cy = Sheet.CentreInTile.Y;
	const float X = bCardAtSphereFront ? 0.5f * Sheet.SphereDiameterUnits * UnitsToCm : 0.f;

	TArray<FVector> V; TArray<FVector2D> UV; TArray<FVector> N; TArray<FProcMeshTangent> T; TArray<FLinearColor> C;
	const FVector2D ST[4] = { FVector2D(0, 0), FVector2D(1, 0), FVector2D(1, 1), FVector2D(0, 1) };
	for (const FVector2D& P : ST)
	{
		V.Add(FVector(X, -(P.X - Cx) * W, (Cy - P.Y) * H));
		UV.Add(P);
		N.Add(FVector(1, 0, 0));
		T.Add(FProcMeshTangent(0, -1, 0));
	}
	const TArray<int32> Tri = { 0, 1, 2, 0, 2, 3 };   // winding not checked in an engine: make the material Two Sided
	CreateMeshSection_LinearColor(0, V, Tri, N, UV, C, T, false);
}

FTransform UTrue3DCardComponent::ObjectFrame() const
{
	if (const USceneComponent* Parent = GetAttachParent()) { return Parent->GetComponentTransform(); }
	FTransform F = FallbackFrame; F.SetLocation(GetComponentLocation()); return F;
}

void UTrue3DCardComponent::PickTile(const FVector& L, int32& OutColumn, int32& OutRow, int32& OutNextColumn, float& OutBlend) const
{
	// The sheet's camera (true3d_sheet.py, cam()): model front = -Y, up = +Z, yaw walks the camera to the object's left (+X).
	// Unreal object frame: front = +X, up = +Z, left = -Y. So model (x, y, z) = Unreal (-Y, -X, Z) and
	//   yaw = atan2(model x, -model y) = atan2(-L.Y, L.X),   elevation = asin(L.Z).
	const float Yaw = FMath::Fmod(FMath::RadiansToDegrees(FMath::Atan2(-L.Y, L.X)) + 360.f, 360.f);
	const float Elev = FMath::RadiansToDegrees(FMath::Asin(FMath::Clamp(L.Z, -1.0, 1.0)));

	const float Pos = Yaw / Sheet.YawStepDegrees;                 // 0 .. Columns
	if (bBlendYaw)
	{
		const int32 C0 = FMath::FloorToInt(Pos);
		OutColumn = C0 % Sheet.Columns; OutNextColumn = (C0 + 1) % Sheet.Columns; OutBlend = Pos - C0;
	}
	else
	{
		OutColumn = FMath::FloorToInt(Pos + 0.5f) % Sheet.Columns; OutNextColumn = OutColumn; OutBlend = 0.f;
	}

	OutRow = 0; float Best = TNumericLimits<float>::Max();       // nearest listed elevation; the list need not be evenly spaced
	for (int32 i = 0; i < Sheet.ElevationDegrees.Num(); ++i)
	{
		const float D = FMath::Abs(Sheet.ElevationDegrees[i] - Elev);
		if (D < Best) { Best = D; OutRow = i; }
	}
}

void UTrue3DCardComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	if (!bLoaded) { return; }
	const APlayerCameraManager* Cam = UGameplayStatics::GetPlayerCameraManager(this, 0);
	if (!Cam) { return; }

	const FTransform Frame = ObjectFrame();
	const FVector ToCamWorld = (Cam->GetCameraLocation() - GetComponentLocation())   /* the card's own place, not the parent's: they differ when the card has a relative offset */.GetSafeNormal();
	if (ToCamWorld.IsNearlyZero()) { return; }

	// Turn the card: +X at the camera, +Z as near the object's up as it can be (this is the sheet camera's own up).
	SetWorldRotation(FRotationMatrix::MakeFromXZ(ToCamWorld, Frame.GetUnitAxis(EAxis::Z)).Rotator());

	int32 Col, Row, Col2; float Blend;
	PickTile(Frame.InverseTransformVectorNoScale(ToCamWorld), Col, Row, Col2, Blend);
	if (Mid)
	{
		Mid->SetScalarParameterValue(TEXT("Column"), Col);
		Mid->SetScalarParameterValue(TEXT("Row"), Row);
		Mid->SetScalarParameterValue(TEXT("Column2"), Col2);
		Mid->SetScalarParameterValue(TEXT("Blend"), Blend);
	}
}
