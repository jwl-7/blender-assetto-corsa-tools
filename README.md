# Blender KN5/KSANIM Exporter

Blender add-on for Assetto Corsa modding: export cars, tracks, drivers, and pedestrians to KN5, animations to KSANIM, and set up tracks without ksEditor.

## Features

### KN5 Export
* File format version 5
* Export blender car -> kn5
* Export blender track -> kn5
* Process ksEditor Persistence (`fbx.ini`) on export
* Blender mesh objects as kn5 geometry
* Blender image textures as kn5 textures
* Texture mapping with UV maps or flat mapping
* Multiple materials per object
* Bundle texture folder

### KSANIM Export
* Export blender anim -> ksanim
* Export all objects, selected objects, or selected bones
* Driver animations: reverse animation, `DRIVER_` -> `DRIVER:` bone names, bone rotation fix
* Export `driver_base_pos.knh`

### Track Tools
* Create AC objects: start grid, pit boxes, hotlap start, timing gates
* Export FBX for ksEditor with the settings AC expects
* Generate `fbx.ini` without ksEditor
* Convert textures to DDS with NVIDIA Texture Tools

### Car Tools
* Create simple suspension empties (`SUSP_`, `WHEEL_`)
* Create complex suspension empties (`HUB_`, `SUSP_`, `WHEEL_`)
* Create steering empties (`STEER_HR`, `STEER_LR`)

### Mixamo / Character Tools
* One-click Mixamo fix: add `acroot` bone, rename `mixamorig<N>:` bones to `mixamorig:`, fix scale
* Add 90° rotation to an armature or to any selected objects
* Configure character `fbx.ini`: material values, and texture slots filled from the Blender image nodes
* Log the mesh -> material -> texture mapping

## Technical

* Automatically loads textures listed in the `fbx.ini` from the `texture` folder, even when they are not bound to a node in blender
* `fbx.ini` settings override Blender material settings, including `0` values
* Hardcoded texture slots to ensure proper mapping
* Tangent space calculations ensures cars have proper reflections
* Bounding sphere calculation updated for cars
* AC objects (`AC_START_0`, `AC_PIT_0`, ...) export to kn5 as plain nodes with the correct position and direction

## Requirements

* Blender 4.2+
* [NVIDIA Texture Tools Exporter](https://developer.nvidia.com/texture-tools-exporter) (only for DDS conversion)

## Install

1. Download the `blender_assetto_corsa_tools.zip` from the [latest Release](https://github.com/jwl-7/blender-assetto-corsa-tools/releases/latest).
2. Start Blender and drag the zip file into the Blender window
    - Or go to `Edit` > `Preferences` > `Get Extensions`, click the `v` menu (top right) > `Install from Disk...` and select the zip file
3. Make sure the `Assetto Corsa Tools` extension is enabled
4. Press `N` and then go to `Assetto Corsa` tab

If NVIDIA Texture Tools is not installed at the default location, set the path to `nvtt_export.exe` in the add-on preferences.

## Usage

### Tracks (without ksEditor)
1. Save the `.blend` in the folder the track will be exported to
2. In `Track Tools`, place the 3D cursor and add AC objects
    - The first start / pit is placed at the 3D cursor (rotate the cursor to set the direction), the next ones are placed behind it
    - The triangle tip points in the driving direction
3. Click `Convert Textures to DDS` (writes the `/texture` folder)
4. Click `Generate fbx.ini`
    - Image textures are listed as `<image name>.dds`, materials without an image texture get a solid color `<material name>.dds`, AC objects use `NULL.dds`
    - Materials without shader properties get `ksPerPixel` track defaults (`ksAmbient`, `ksDiffuse`, `ksSpecular` = 0.2, `ksSpecularEXP` = 10)
    - If the `fbx.ini` already exists, existing materials and nodes keep their values
5. Go to `File` > `Export` > `Assetto Corsa 3D (.kn5)` and export to the same folder

### Tracks (with ksEditor)
1. Follow steps 1 - 3 above
2. Click `Export FBX for ksEditor` (also writes `<name>.fbx.ini` by default)
3. Open the FBX in `ksEditor`, adjust, and save the kn5

### Cars
1. Open up `ksEditor`
2. Go to `File` > `Open FBX` and load car FBX
3. Go to `File` > `Save Persistence` (generates `fbx.ini`)
4. Close `ksEditor`
5. Open `Blender`
6. Ensure the following are in the same folder where the `KN5` will be exported:
    - `fbx.ini`
    - `/texture` folder
7. Go to `File` > `Export` > `Assetto Corsa 3D (.kn5)`

### Suspension and Steering Empties
1. Place the 3D cursor at the center of the car, on the ground
2. In `Car Tools`, click the button you need
    - `Create Simple Suspension`: `SUSP_` and `WHEEL_` for each corner
    - `Create Complex Suspension`: `HUB_` for each corner, with `SUSP_` and `WHEEL_` under it
    - `Create Steering`: `STEER_HR` and `STEER_LR`, under `COCKPIT_HR` and `COCKPIT_LR` if the car has them
    - Empties that already exist are left as they are
3. Move the empties onto the car. `SUSP_` and `WHEEL_` must stay at the same position

### Animations
1. Import `.fbx`
2. For Mixamo rigs, select the armature and click `One-Click Mixamo Fix`
    - Otherwise, create a root bone on the armature (ex: `acroot`)
3. Go to `File` > `Export` > `Assetto Corsa Animation (.ksanim)`
    - Exports the full frame range of the animations in use

### Driver Animations
1. Pose the driver rig and select the arm bones in Pose Mode
2. Go to `File` > `Export` > `Assetto Corsa Animation (.ksanim)`
3. Enable `Selected Bones`, `Reverse Animation`, and `Fix bone rotation`
    - `DRIVER_` bones are written as `DRIVER:` automatically
4. For the driver position, set the frame to 0, select the armature, and enable `Export driver_base_pos.knh` with `Selected Objects`

## Credits

- Thomas Hagnhofer: [KN5 Exporter](https://site.hagn.io/assettocorsa/blender-kn5-exporter)
- N Murdoch: [KSANIM Exporter](https://www.overtake.gg/downloads/blender-ksanim-knh-exporter.30388/)
- Paul Greveson: [AC Tools](https://github.com/moppius/blender-assetto-corsa-tools)
- Phineas Engl: AC Tools Blender extension (track objects and FBX export)
