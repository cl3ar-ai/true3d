// True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
// True 3D  -  MIT licence
// DRAFT, UNTESTED: written without an Unreal build. Expect small compile fixes.
// Draws a True 3D sheet (true3d_sheet.py make) as one two-triangle card that faces the camera and shows
// the tile taken from the nearest angle. Needs the modules "ProceduralMeshComponent" and "Json" in your Build.cs.
#pragma once

#include "CoreMinimal.h"
#include "ProceduralMeshComponent.h"
#include "True3DCardComponent.generated.h"

class UMaterialInterface;
class UMaterialInstanceDynamic;
class UTexture2D;

/** Layout read from <prefix>_sheet.json (format "true3d-sheet", version 1). */
USTRUCT(BlueprintType)
struct FTrue3DSheetInfo
{
	GENERATED_BODY()

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") int32 Columns = 16;              // "columns": yaw steps
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") int32 Rows = 3;                  // "rows": elevations
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") FVector2D TilePixels = FVector2D(512, 512);   // "tile": [w, h]
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") float YawStepDegrees = 22.5f;    // "yaw_step_degrees"
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") TArray<float> ElevationDegrees;  // "elevation_degrees", row 0 first
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") FVector2D CardSizeUnits = FVector2D(1, 1);    // "card_size_units": [w, h], model units
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") FVector2D CentreInTile = FVector2D(0.5, 0.5); // "centre_in_tile": from the tile's left and top
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") float SphereDiameterUnits = 1.f; // "sphere_diameter_units"
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") FString ColourFile;              // "colour"
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") FString DepthFile;               // "depth"
};

/**
 * Attach it UNDER another component (not as the root): the parent gives the object's frame
 * (+X = the object's front, +Z = up); this component turns itself to the camera every frame.
 * Replace YOURGAME_API with your module's export macro.
 */
UCLASS(ClassGroup = (Rendering), meta = (BlueprintSpawnableComponent))
class YOURGAME_API UTrue3DCardComponent : public UProceduralMeshComponent
{
	GENERATED_BODY()

public:
	UTrue3DCardComponent(const FObjectInitializer& ObjectInitializer);

	/** Full path of <prefix>_sheet.json, or a path relative to the project's Content folder. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "True 3D") FString SheetJsonPath;

	/** A material that uses MF_True3D_TileUV (see MATERIAL_FUNCTION.md). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "True 3D") TObjectPtr<UMaterialInterface> BaseMaterial;

	/** The imported <prefix>_sheet.png. If empty, the PNG named in the json is loaded from beside the json at run time. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "True 3D") TObjectPtr<UTexture2D> ColourTexture;

	/** Optional: the imported <prefix>_sheet_depth.png (sRGB off). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "True 3D") TObjectPtr<UTexture2D> DepthTexture;

	/** Unreal centimetres for one model unit (100 if the model was made in metres). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "True 3D") float UnitsToCm = 100.f;

	/** Mix the two nearest yaw tiles (true3d_sheet.py preview --blend) instead of showing the nearest one. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "True 3D") bool bBlendYaw = false;

	/** Move the card to the near side of the bounding sphere, so a material can push pixels back with the depth sheet. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "True 3D") bool bCardAtSphereFront = false;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "True 3D") FTrue3DSheetInfo Sheet;

	/** Reads the json, builds the quad, makes the dynamic material. False if the json could not be read. */
	UFUNCTION(BlueprintCallable, Category = "True 3D") bool LoadSheet();

	/** Pure maths, no engine state: the tile for a unit direction from the object to the camera, given in the object's frame. */
	UFUNCTION(BlueprintPure, Category = "True 3D")
	void PickTile(const FVector& ToCameraInObjectFrame, int32& OutColumn, int32& OutRow, int32& OutNextColumn, float& OutBlend) const;

	virtual void BeginPlay() override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

private:
	void BuildQuad();
	FTransform ObjectFrame() const;

	UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> Mid;
	FTransform FallbackFrame;   // used only when there is no attach parent
	bool bLoaded = false;
};
