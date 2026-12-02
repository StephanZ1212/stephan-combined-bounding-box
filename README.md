# Combined Bounding Box

Blender add-on that reads and resizes the **bounding box of the selected mesh objects** in real time, with a viewport overlay showing the box and its X/Y/Z dimensions.

- Blender **5.2+** (developed on 5.2.5 LTS), Object Mode
- Panel: 3D Viewport > Sidebar (`N`) > **Item** > **Combined Bounding Box** (right below *Transform*)
- Bahasa Indonesia: see [README.id.md](README.id.md)

## How the box behaves

| Selection | Editable box | Dimensions | Extra boxes |
|---|---|---|---|
| **One mesh** (*Follow Object Rotation* on, default) | The object's **local box**; it rotates with the object | Size along the object's own axes (like Blender's *Dimensions*) | none |
| **One mesh** (*Follow Object Rotation* off) | The **global box** of that object, aligned with the world axes | Size along world X/Y/Z | The object's thin local box (display only) |
| **Several meshes** | The **global box**, aligned with the world axes | Size along world X/Y/Z | A thin **local box per object** (follows each object's rotation). Display only, never edited |

Bounds come from the **evaluated** geometry, so modifiers and Geometry Nodes are included.

## Features

- Live box and dimensions, no refresh button. Keyframe animation, playback and scrubbing update the box in real time.
- Editable **Dimensions X/Y/Z**: typing or dragging resizes the selection immediately.
- **Resize Mode**: *Independent* (default, edited axis only) or *Proportional* (one factor for all axes).
- **Resize Pivot**: *Active Object Origin* (default), Median Point, 3D Cursor, World Origin.
- **Viewport overlay**: orange editable box + `X / Y / Z` labels using the scene units; follows *Show Overlays*.
- Relative positions are preserved, scale is not applied destructively, unselected objects are untouched.
- Undo (`Ctrl+Z`): edits are normal undo steps (a drag is one step). Overlay / mode / pivot changes do not touch undo history.

## Install

```
python build_zip.py
```

Then in Blender: *Edit > Preferences > Add-ons > Install from Disk...* and pick `dist/combined_bounding_box_v0.0.2.zip`.

## Tests

```
blender -b --factory-startup --python tests/test_addon.py
```

## Known limitations (v0.0.2, pre-release)

- Objects with active constraints, or parented with a non-Object parent type (bone, vertex...), are rejected with a warning.
- In multi selection the global box is scaled along the world axes. Non-uniform scaling of objects rotated at arbitrary angles introduces shear that Blender cannot store in loc/rot/scale, so the result is approximate (the add-on warns). Single selection is exact for any rotation, and so is any 90 degree rotation.
- Modifiers that depend on the object's own transform or on other objects (e.g. world-space textures, Boolean with another object) can make the resized result differ slightly from the typed value; the add-on warns in that case.
- At most 256 per-object marker boxes are drawn in multi selection.
- Animated transforms are overwritten again by their F-curves on frame change.
- Overlay labels use adaptive units; a fixed *Length* unit in Scene properties is not forced in the labels.
- Blender cannot inject controls into the built-in Transform panel, so this is a separate panel placed directly below it.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE).
