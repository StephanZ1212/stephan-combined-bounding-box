# Combined Bounding Box

Blender add-on that reads and resizes the **combined bounding box** of all selected mesh objects in real time, with a viewport overlay showing the box and its X/Y/Z dimensions.

- Blender **5.2+** (developed on 5.2.5 LTS), Object Mode
- Panel: 3D Viewport > Sidebar (`N`) > **Item** > **Combined Bounding Box** (right below *Transform*)
- Bahasa Indonesia: see [README.id.md](README.id.md)

## Features

- Live combined **world-axis-aligned** bounding box (AABB) of selected meshes; no refresh button.
- Bounds come from the **evaluated** geometry, so modifiers and Geometry Nodes are included.
- Editable **Dimensions X/Y/Z**: typing or dragging resizes the selection immediately.
- **Resize Mode**: *Proportional* (one scale factor for all axes) or *Independent* (edited axis only).
- **Resize Pivot**: Median Point, 3D Cursor, Active Object Origin, World Origin.
- **Viewport overlay**: wireframe box + `X / Y / Z` labels using the scene units; follows *Show Overlays*.
- Relative positions are preserved, scale is not applied destructively, unselected objects are untouched.
- Undo (`Ctrl+Z`): edits are normal undo steps (a drag is one step). Overlay / mode / pivot changes do not touch undo history.

## Install

```
python build_zip.py
```

Then in Blender: *Edit > Preferences > Add-ons > Install from Disk...* and pick `dist/combined_bounding_box_v0.0.1.zip`.

## Tests

```
blender -b --factory-startup --python tests/test_addon.py
```

## Known limitations (v0.0.1, pre-release)

- Objects with active constraints, or parented with a non-Object parent type (bone, vertex...), are rejected with a warning.
- Non-uniform world-axis scaling of objects rotated at arbitrary angles introduces shear that Blender cannot store in loc/rot/scale; the add-on warns that the result is approximate. 90 degree rotations are exact.
- Modifiers that depend on the object's own transform or on other objects (e.g. world-space textures, Boolean with another object) can make the resized result differ slightly from the typed value; the add-on warns in that case.
- Animated transforms are overwritten again by their F-curves on frame change.
- Overlay labels use adaptive units; a fixed *Length* unit in Scene properties is not forced in the labels.
- Blender cannot inject controls into the built-in Transform panel, so this is a separate panel placed directly below it.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE).
