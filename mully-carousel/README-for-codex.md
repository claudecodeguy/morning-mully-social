# Morning Mully issue carousel: add this to the social posting system

## What to build
Every time a new Morning Mully issue goes out (Mon, Wed and Fri at 11:00am ET on beehiiv), the system makes a 6-slide Instagram carousel from that issue and posts it to Instagram and Facebook through Buffer. The goal is newsletter signups, so the slides give away the best parts of the issue and the last slide says "Link in bio to get the next one."

Do not use an AI image model for these slides. AI images misspell words and drift from the design. The slides are rendered from the HTML template in this folder, so they look the same every time and the text is exact. The AI model only writes the text, as JSON.

## Files in this folder
- `template.html`: the slide design. Don't change the look. Slide 6 (signup) is fixed copy.
- `fonts/`: Bricolage Grotesque and DM Sans (both OFL licensed). Keep them next to the template.
- `writer-prompt.md`: system prompt for the model that writes the slide text.
- `slides.schema.json`: the JSON the model must return. Use structured outputs / JSON mode with this schema.
- `validate.py`: checks the JSON against the issue text. Nothing posts unless it passes.
- `render.py`: turns the JSON into `slide1.png` to `slide6.png` (1080x1440, 3:4). Exits with code 2 if any text overflows.
- `example/slides.json` and `example/out/`: a real example (the Nov. 25 issue) and what it should look like.

## Pipeline (run once per new issue)
1. **Detect the new issue.** After 11:00am ET on Mon/Wed/Fri, find the newest post on morningmully.beehiiv.com (or the publication's RSS feed if it's switched on in beehiiv). Keep a record of issue URLs already posted so an issue is never posted twice.
2. **Get the issue text.** Fetch the post page and pull out the readable text of the article body (headings, paragraphs, list items). Save it as `issue.txt`.
3. **Write the slide text.** Call the model with `writer-prompt.md` as the system prompt, the issue URL and `issue.txt` as the user message, and `slides.schema.json` as the response format.
4. **Validate.** Run `python validate.py slides.json issue.txt`. If it fails, send the printed problems back to the model once ("Fix these problems and return the full JSON"), then validate again. If it still fails, stop and alert Mike with the problems. Don't post.
5. **Render.** `pip install playwright && playwright install chromium`, then `python render.py slides.json out/`. Exit code 2 means text overflowed a slide: send the model "Shorten the text on <slide>" once, then validate and render again. If it overflows again, stop and alert Mike.
6. **Host the images.** Buffer's API only takes images by public URL, and the URL has to stay reachable until the post publishes. Upload the 6 PNGs to whatever public storage the system already uses for the meme videos and keep them at least 7 days.
7. **Post through Buffer** (details below): one Instagram carousel post and one Facebook post, both with the 6 images in order (slide1 first), the caption, and the hashtags.
8. **Log it**: issue URL, Buffer post IDs, time, and the slides JSON.

## Buffer details (checked Nov. 30, 2026)
- API: GraphQL at `https://api.buffer.com`, header `Authorization: Bearer <API key>`. The key is created by the organization owner in Buffer. Docs: https://developers.buffer.com
- Create posts with the `createPost` mutation: `text`, `channelId`, `schedulingType: automatic`, `mode` (`addToQueue`, or `customScheduled` with `dueAt`), and `assets`, which is an ordered list where each entry is `{ image: { url: "https://..." } }`. Put the 6 slides in order.
- **Instagram carousel:** Buffer supports Instagram carousels (up to 10 images through the API). The first image sets the aspect ratio for the whole carousel. Our slides are all 1080x1440 (3:4), and Instagram shows 3:4 in full. The Instagram account must be a Professional account to publish automatically. Set the Instagram post type to a regular feed post (not a story or reel).
- **Not confirmed in Buffer's API docs:** that passing several image assets creates an Instagram carousel or a Facebook multi-photo post. Buffer's app does this, so it should work. **Test it first** with `saveToDraft: true` on both channels, check the drafts in Buffer, and only then switch to live posting. If Facebook won't take several images, post slide 1 alone to Facebook with the same caption.
- **YouTube:** skip. Buffer's YouTube channel is for video (Shorts), so carousels don't apply.
- **Caption:** Instagram text = `caption` + a blank line + the 5 `hashtags_instagram` separated by spaces. Facebook text = `caption` + a blank line + `hashtags_facebook`. Instagram allows 5 hashtags at most.
- **Timing:** post the same day, after the issue is out (for example 12:30pm ET), or into the next open queue slot.
- **Rate limits:** Buffer's free plan allows 1,000 API requests per channel every 30 days, which is far more than this needs.

## Approval
As of December 2, 2026, the publisher is authorized to **publish automatically** after validating that day's source, text, six rendered slides, and both target channels. This replaces the earlier first-week draft-only policy. If validation fails, a source is missing, or an existing post is ambiguous, stop safely and alert rather than publishing unverified work.

## Rules that must never change
- Every fact, number, price and quote on a slide comes from that day's issue. The validator enforces this. Don't loosen it.
- Mike lines come only from the issue's Mike's Take (word for word) or the approved list in `validate.py` and `writer-prompt.md`. Only Mike adds lines to that list.
- Slide 6 copy is fixed. Don't let the model write it.
- No photos of real people, and no news photos or logos, on any slide.
