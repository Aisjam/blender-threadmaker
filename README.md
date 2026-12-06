# ThreadMaker

[← Back to Aisjam's Blender Tools](https://github.com/Aisjam/Blender)

**It just makes threads.**

ThreadMaker is a small Blender add-on that turns selected cylindrical geometry into a screw thread. No fussing around trying to align Screw modifiers, separate profiles or Boolean cutters. Select the geometry, run ThreadMaker, and adjust the result.

It's intended for visual modelling, not engineering-accurate or manufacturing-ready threads.

![Select the cylindrical geometry](images/01-selection.webp)

![ThreadMaker and its adjustment panel](images/02-threadmaker.webp)

## Installation

Requires Blender 4.2 or newer. Tested on Blender 4.3.2.

1. [Download ThreadMaker v0.4.0](dist/ThreadMaker-0.4.0.zip).
2. In Blender, open **Edit > Preferences > Get Extensions**.
3. Choose **Install from Disk** and select the ZIP.

## How to use

1. In Edit Mode, select the cylinder's side faces or its two boundary edge loops.
2. Press **F3** and search for **ThreadMaker**.
3. Adjust the pitch, width, depth, taper, bevel and runout using **F9** (Adjust Last Operation).

Use **Cut Only** to create and select the helical strips for manual shaping. Enable **Generate Cap Thread** to create a matching internal sleeve with clearance and reversible entry relief. The sleeve is selected; use **P > Selection** to separate it.

## Runout topology (v0.4.0)

**Snapped** is now the default. End-ring intersections snap to the cylinder's existing vertex columns; collapsed cells and inactive edges are dissolved without moving the original rims. Set Snap Threshold to 2.5% as a starting point. This can leave triangles or n-gons at the termination, but avoids unnecessary quad transition patches. Cut Only retains the original helical selection.

![Legacy, Quad Runout and Snapped Runout side by side](images/06-runout-comparison.webp)

**Quad Runout** remains available. The helical profile fades into the cylinder without collapsing its vertices. Local quad transition patches preserve the original boundary rings and the main helical edge flow. Choose Legacy to use the previous mixed-topology mode.

Choose Depth, Width or Combined runout. Start with Depth and zero extra Runout Samples for clean topology; add samples if a long or short fade needs more definition. In Quad Runout mode the selected band is all quads, while existing end caps and the optional cap sleeve are unchanged. Local poles remain, so check bevel/subdivision results for your particular mesh.

![Threads used in a bottle and packaging visualisation](images/03-packaging.webp)

ThreadMaker preserves the selected band's boundary geometry but rebuilds the faces inside it, so UVs may need to be reapplied. The cap option is for cylindrical external threads, not tapered necks.

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE).


## Acknowledgements

ChatGPT assisted with implementation. I did the the UX and interface.

---

## Support & Connect

If you find this tool useful, consider giving the repository a ⭐ on GitHub. It helps others discover the project and supports the continued development of free creative tools.

- [Website](https://aisjam.com.au/)
- [GitHub](https://github.com/Aisjam)
- [YouTube — Aisjam](https://www.youtube.com/@Aisjam)
- [YouTube — Aisjam 3D](https://www.youtube.com/@aisjam3D)
- [YouTube — Aisjam Immersive](https://www.youtube.com/@AisjamImmersive)
- [Explore more Blender tools](https://github.com/Aisjam/Blender)

Created by [Aisjam](https://aisjam.com.au/)
