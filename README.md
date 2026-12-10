# Combined Bounding Box

Blender add-on that reads and resizes the **bounding box of the selected mesh objects** in real time, including during timeline scrubbing and keyframe playback, with a viewport overlay showing the box and its X/Y/Z dimensions.

- Blender **5.2+** (developed on 5.2.5 LTS), Object Mode
- Panel: 3D Viewport > Sidebar (`N`) > **Item** > **Combined Bounding Box** (right below *Transform*)
- Bahasa Indonesia: see [README.id.md](README.id.md)

## How the box behaves

| Selection | Editable box | Dimensions | Extra boxes |
|---|---|---|---|
| **One mesh**, *Follow Object Rotation* on (default) | The object's **local box**; it rotates with the object | Along the object's own axes (like Blender's *Dimensions*) | none |
| **One mesh**, *Follow Object Rotation* off | The object's **world-aligned box** | Along world X/Y/Z | none |
| **Several meshes** (default) | The **global box**, aligned with the world axes | Along world X/Y/Z | A thin **marker box per object** that always follows that object's rotation (no labels). Display only |
| **Several meshes**, *Follow Active Selection Rotation* on | The global box aligned with the **active / last selected** object | Along that object's axes | same markers |

Bounds come from the **evaluated** geometry, so modifiers, Geometry Nodes and animation are included.

## Panel

- **Selection header**: `Selected: 1 Mesh (Name)`, `Selected: N Meshes` or `No Mesh Object Selected`.
- **Viewport Overlay**: *Show Bounding Box & Dimensions*, and *Follow Object Rotation* (single selection).
- **Dimensions** / **Global Dimensions**: editable X/Y/Z, aligned fields, with the axes in use shown below.
- **Resize Mode** (own box): *Proportional* and *Independent* buttons side by side (Independent is the default).
- **Resize Pivot** (separate box): *Active Object Origin* (default), Median Point, 3D Cursor, World Origin.
- **Advanced** (collapsed by default; shown whenever at least one mesh is selected). With a single mesh it holds *Viewport Decimals*; with 2+ meshes it also holds the options below:
  - *Follow Active Selection Rotation* (default off).
  - *Tight Mesh Bounds* (default **on**, right below it): the global box is measured from the real outermost mesh vertices along the box axes. A mesh with a local rotation then only contributes its actual extent instead of its rotated local box, so the box is the true world-axes (or reference-axes) bound of the geometry. Off: the box is built from each object's local box corners (the old behaviour, slightly larger for rotated, non-box-shaped meshes).
  - *Viewport Decimals* (default 3, 0 to 6, right below it): maximum number of decimals shown in the X/Y/Z dimension labels in the 3D Viewport; trailing zeros are dropped, like Blender's own fields (e.g. `1070.2 mm`, never `1070.200 mm`). It applies to every selection and is available in Advanced for a single mesh as well.
  - *Selected Objects*: one collapsible row per object (`Object (Mesh data)`). Expand a row to edit that object's own X/Y/Z. Only that object scales (along its own axes, around its own origin, respecting the Mode); its children and the other selected objects stay put, and the global box updates.

## Features

- Units follow *Scene > Units*: fields and overlay labels use the same unit (all cm when the Length unit is Centimeters, all m for Meters, etc.; Adaptive lets Blender choose).
- Live box and dimensions, no refresh button; selection, transforms, modifiers, keyframes, playback and scrubbing all update it.
- Relative positions are preserved, scale is not applied destructively, unselected objects are untouched.
- Undo (`Ctrl+Z`): global and per-object edits are normal undo steps (a drag is one step). Overlay / mode / pivot / drawer toggles do not touch the undo history.
- Division by zero is prevented: a flat axis (e.g. a plane's Z) is rejected with a warning.

## Install

```
python build_zip.py
```

Then in Blender: *Edit > Preferences > Add-ons > Install from Disk...* and pick `dist/combined_bounding_box_v0.2.3.zip`.

## Tests

```
blender -b --factory-startup --python tests/test_addon.py
blender -b --factory-startup --python tests/test_upgrade.py   # installing over an older copy
```

## Known limitations (v0.2.3, pre-release)

- Objects with active constraints, or parented with a non-Object parent type (bone, vertex...), are rejected with a warning.
- Multi selection scales the global box along its axes. Non-uniform scaling of objects that are rotated differently from those axes introduces shear that Blender cannot store in loc/rot/scale, so the result is approximate (the add-on warns). Single selection and per-object edits are exact for any rotation.
- Modifiers that depend on the object's own transform or on other objects (e.g. world-space textures, Boolean with another object) can make the resized result differ slightly from the typed value; the add-on warns in that case.
- At most 256 marker boxes are drawn and 100 rows are listed in Advanced.
- *Tight Mesh Bounds* reads the evaluated mesh vertices (cached until the geometry changes). Objects whose mesh does not hold all their geometry (for example Geometry Nodes instances), and selections above 4 million vertices, fall back to the local box corners. It applies to multi selection only; a single object keeps its exact local box.
- Which rows are expanded in Advanced is session state (not saved in the .blend).
- Resizing a property that has keyframes is overwritten again by its F-curve on the next frame change.
- Blender cannot inject controls into the built-in Transform panel, so this is a separate panel placed directly below it.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE).
