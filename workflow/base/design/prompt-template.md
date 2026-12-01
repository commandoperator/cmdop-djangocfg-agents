# Prompt templates

Fill-in prompts for the two kinds of image request in the design flow. Each
line encodes a lesson, noted after it, so the template is not re-derived from
scratch. The product's image tool and series are named in its custom layer.

## An idea-round screen (stage 2)

```text
Now this screen: <SURFACE>, <page family>. The final reference screen of premium
<desktop app | web panel | site> software that would win an Apple Design Award;
<light | dark> theme, <3:2 | 9:19.5>, flat straight-on screenshot, no device frame.

Direction: led by <award A> and <award B>: <the quality, as intent>. Invent the
layout yourself; no generic admin page of stacked bordered boxes.
[Try: <one or two ideas>.]

Content inventory (words only):
- <subject>: <exact copy>
- <what needs the person>: <exact copy>
- <the list>: <exact copy, real-looking values>
- <what is happening now>: <exact copy>

Rules: exactly one dark primary action (<its label>); status is a dot plus its
word, never a tinted pill; no gradients, no fake logos, no lorem ipsum, no
feature that is not listed above.

The whole application, for context (keep the shell consistent with it):
<brief.md, whole>
```

Why each line is there:

- **Screen first, brief last.** The image tool may refuse a prompt whose
  start matches a recent one, and every prompt shares the brief.
- **The award named in words.** It carries most of the quality even without
  images. Without a named bar, the model drifts into a generic SaaS dashboard.
- **"Invent the layout".** Never attach a screenshot of the current page or
  a template. It was copied twice even when labelled "content only".
- **"Exactly one dark primary action".** Otherwise the model adds a second
  one.
- **"Dot plus its word".** Otherwise the model turns status words into tinted
  pills.

Up to two award images may be attached, with "take their qualities, not their
colours or content".

## A final render (stage 6)

Use [wireframe to render](wireframe-to-render.md): the verb is "Redesign this
screen". Image 1 is the wireframe (drawn from the pick), and it is only the
content and priority map. Image 2 is the picked screen, and it gives the look.
The numbered ideas come from the pick's register entry. Never write "keep the
layout exactly" or "same positions".

## Pacing

- All sessions on one image account share its limits. Plan the key families
  first (the home, a list, a detail, activity) and budget the rest per day.
- Queue the jobs and collect each result. Do not run parallel bursts.
- After a crash, check that a collected picture is really yours before
  keeping it.
- At most two attempts per direction.
