# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
# exit 0 = no game seen, exit 3 = a game or full-screen window is running. Reads only; closes nothing.
$names = 'cs2','Mordhau-Win64-Shipping','Aimbeast','aimlab','VALORANT','FortniteClient-Win64-Shipping','eldenring','RocketLeague','javaw','Minecraft.Windows','GTA5','r5apex','Overwatch','dota2','UnrealEditor','UnrealEditor-Cmd'
$p = Get-Process -ErrorAction SilentlyContinue | Where-Object { $names -contains $_.ProcessName -or $_.Path -like '*steamapps\common*' }
if ($p) { $p | ForEach-Object { "GAME: $($_.ProcessName) pid $($_.Id)" }; exit 3 }
"no game running"; exit 0
