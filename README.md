# Camera Plane Manager

A Blender addon for managing camera-aligned image planes with intuitive distance controls.



https://github.com/user-attachments/assets/0b38f481-8dd6-446e-9e11-f09d8afa6403



## Features

- Import images as planes that automatically align with cameras
- Automatic plane scaling based on camera FOV and distance
- Works with perspective and orthographic cameras
- Import several images at once, layered in depth with adjustable spacing
- Choice of shadeless, emission or principled material, with optional alpha
- Distance control through either:
  - Numeric input in the properties panel
  - Visual control using an empty object in the 3D viewport
- Plane list on the camera: select, set distance and toggle visibility for every plane from one place
- Support for camera shifts and proper perspective scaling
- Ability to add/remove visual distance controls at any time
- Maintains proper scaling when camera parameters change
- One-click upgrade for planes made with version 1.1.0 or earlier

## Installation

1. Download the latest release (`camera-plane-manager-addon.py`)
2. Open Blender and go to Edit > Preferences
3. Open the "Add-ons" section
4. Choose "Install from Disk..." from the drop-down menu in the top right (Blender 4.2 and newer) or click "Install..." (Blender 4.0 and 4.1), then select the downloaded file
5. Enable the addon by checking its checkbox

On Blender 4.0 and 4.1 the bundled "Import Images as Planes" addon is enabled automatically. From Blender 4.2 that importer is built in, so nothing else is needed.

## Usage

### Importing New Planes

1. Select a camera in your scene
2. In the Object Properties panel, find the "Camera Plane Manager" section
3. Click "Import Camera Plane"
4. Select your image file(s)
5. Adjust the settings in the file browser sidebar:
   - **Distance**: distance from the camera to the first plane
   - **Spacing**: extra distance added for each additional image
   - **Scale**: size of the plane relative to the camera frame
   - **Shader** and **Use Alpha**: how the image is shaded
   - **Use Empty for Distance**: create an empty for visual distance control
6. Click "Import Camera Plane"

### Managing Planes from the Camera

With a camera selected, the "Camera Plane Manager" section lists every plane attached to it, nearest first. For each plane you can:

- Click its name to select it
- Edit its distance
- Toggle its viewport and render visibility

### Managing a Single Plane

1. Select the plane
2. In the Object Properties panel, find the "Camera Plane Manager" section
3. Adjust the distance and scale values directly
4. Click "Add Empty Control" to add visual distance control
5. Click "Remove Empty Control" to remove it (the plane keeps its current distance)
6. Use "Select Camera" or "Select Empty" to jump to the related objects

### Using Empty Controls

When an empty control is active:

1. The empty appears in front of the camera, where the plane currently sits
2. Move the empty freely in 3D space
3. The plane's distance follows the straight-line, world-space distance between the camera and the empty
4. The empty stays in place when the camera moves
5. The numeric distance field is driven by the empty and cannot be edited until the empty control is removed

### Upgrading Planes from Older Versions

Planes created with version 1.1.0 or earlier store their settings in a way that Blender 5.0 and newer no longer connect to the panel. Select such a plane and click "Upgrade Camera Plane" in the "Camera Plane Manager" section. The plane keeps its distance, scale and empty control.

## Requirements

- Blender 4.0 or newer (including 5.x)

## Changelog

### 1.2.0

- Fixed the distance and scale fields having no effect in Blender 5.0 and newer
- Fixed the import failing in Blender 5.0 and newer when "Use Empty for Distance" was enabled
- Fixed the "Import Images as Planes" error on startup in Blender 4.2 and newer
- Empty controls now measure true world-space distance instead of only the world Y axis
- Empty controls are created on the camera's view axis, at the plane's position
- Removing an empty control keeps the plane at its current distance
- Added orthographic camera support
- Added spacing, shader and alpha options to the importer
- Added the plane list on the camera and select buttons on the plane
- Added "Upgrade Camera Plane" for planes made with older versions

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Author

Cristian Omar Jimenez

## Version

1.2.0
