# ThreadMaker

**It just makes threads.**

ThreadMaker is a small Blender add-on that turns selected cylindrical geometry into a screw thread. No fussing around trying to align Screw modifiers, separate profiles or Boolean cutters. Select the geometry, run ThreadMaker, and adjust the result.

It's intended for visual modelling, not engineering-accurate or manufacturing-ready threads.

![Select the cylindrical geometry](images/01-selection.webp)

![ThreadMaker and its adjustment panel](images/02-threadmaker.webp)

## Installation

Requires Blender 4.2 or newer. Tested on Blender 4.3.2.

1. [Download ThreadMaker v0.2.0](dist/ThreadMaker-0.2.0.zip).
2. In Blender, open **Edit > Preferences > Get Extensions**.
3. Choose **Install from Disk** and select the ZIP.

## How to use

1. In Edit Mode, select the cylinder's side faces or its two boundary edge loops.
2. Press **F3** and search for **ThreadMaker**.
3. Adjust the pitch, width, depth, taper, bevel and runout using **F9** (Adjust Last Operation).

Use **Cut Only** to create and select the helical strips for manual shaping. Enable **Generate Cap Thread** to create a matching internal sleeve with clearance and reversible entry relief. The sleeve is selected; use **P > Selection** to separate it.

![Threads used in a bottle and packaging visualisation](images/03-packaging.webp)

ThreadMaker preserves the selected band's boundary geometry but rebuilds the faces inside it, so UVs may need to be reapplied. The cap option is for cylindrical external threads, not tapered necks.

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE).

Created by Aisjam. Part of the [Aisjam Blender Tools](https://github.com/Aisjam/Blender) collection.

## Acknowledgements

ChatGPT assisted with implementation. I did the the UX and interface.
