# Master first: characters, mascots and recurring objects

Owner, 2026-12-03. The same idea as [backward design](README.md): get the end result right once, then build from it.
A mascot, a character or any object that appears in many pictures (a device, a product, a vehicle) is first made as
one approved **master picture**. Every later picture starts from that image, given to the image model as a
reference, with a short prompt for the new scene. Nobody describes the character from text again.

Why: a character re-described in every prompt drifts. Each generation redesigns the head, the limbs, the materials,
and every scene needs its own anatomy fight. One approved image carries the identity better than any paragraph.

## 1. Make the master (once)

- One picture of the character **alone**: full body, neutral standing pose, front or three-quarter view so every limb
  and feature can be counted, even studio light, transparent background with real alpha (or plain neutral), no props,
  no scene, no text.
- Iterate until it is right: generate, inspect, refine the concrete defects (see the image tool's own guide). Two or
  three candidates side by side for the owner.
- **The owner approves it.** Until then there is no master, and no scene work starts.
- Optional, once the master is approved: a pose sheet made *from* the master (two or three poses, the same
  character), approved the same way. It adds poses, never a new design.

## 2. Keep it where everyone finds it

In the product's brand assets, one folder per character:

```
<brand assets>/<character>/master/
  <character>-master-v1.png        the approved picture, never edited or overwritten
  <character>-poses-v1.png         optional pose sheet made from the master
  MASTER.md                        what is fixed and how it was made
```

`MASTER.md` holds: approved by whom and when (the owner's words, dated); SHA-256, size and alpha of each file; the
prompt, inputs and tool that made it; the **identity list** (what never changes: silhouette, head, face, limbs,
materials, palette with hex); what may change (pose, camera, scale, light, props). A new version is a new file
(`-v2`) with its own approval; the old one stays, and `MASTER.md` says which is current.

A picture that lives only in a chat or a download folder is not a master. Put the file in the repository first.

## 3. Every later picture starts from the master

- Attach the master as the **first reference image**, plus at most one pose reference. With a series tool, make the
  master the series anchor so a new chat gets it too.
- The prompt names the character by the image, then describes only what is new:
  "Use the character from image 1 exactly: same head, face, body, limbs, materials and colors. Only the pose, camera
  and scene change: <action, scene, composition, light, background>."
- Do not re-describe the anatomy in words beyond one short identity reminder; do not paste the old long character
  prompt.
- A client that cannot attach an image (a chat without file access to the master) gets the file handed over first.
  A text-only resemblance is not a passed reference check.

## 4. Check every result against the master

Put the result beside the master and compare the identity list item by item before anything else. A drift is
fixed by a refine that points at the master ("match image 1 exactly: the head is round, not square; two separate
legs") and never accepted because the scene is nice. The same drift twice: start a fresh chat with the master
attached. Record in the new picture's provenance which master (file and SHA-256) it was made from.

## 5. When the master changes

The owner decides a change; it is made as `-v2` from `-v1` (an edit, not a fresh design), approved, and
`MASTER.md` points to it. Pictures made from `-v1` stay valid until someone replaces them; the asset register says
which master each one used.
