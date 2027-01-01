# Comparison photography

Mike requested real faces and relevant pictures on January 1, 2027. Each reusable photo has a local ID, photographer, source page, license, license URL and crop/focus instructions in `photos.json`. The original subject is checked against the source page. Photo crops remain under the listed license; captions include credits and links automatically.

Do not imply that a pictured player endorses Morning Mully. Photographs occupy separate panels. The surrounding Morning Mully design and the source code are separate from the licensed photo material.

For a new player, add the photo and attribution record, inspect both the wide card crop and the narrow paired-player crop, and then add its ID to the bank. Missing photos fail the render instead of producing a text-only head-to-head. Choice cards have an explicit `option_images` group for every option.

Feed images: 1080x1350. Main content: x=96..984, y=180..1180, inside the center-square preview (y=135..1215). Vertical comparison videos: 1080x1920, with the card contained at x=78, y=300, width=864, height=1080. The main content maps to x=155..866, y=444..1244. It fits a square preview and avoids conservative Reels/Shorts control areas. Comparison videos do not animate or zoom the text/face panels.
