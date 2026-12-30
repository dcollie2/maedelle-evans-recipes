# Recipe site

One file per recipe in `recipes/`, one photo per recipe in `photos/`, same name for both.

To add a recipe:

1. Put the photo in `photos/new-recipe.jpg`.
2. Copy a file in `recipes/` to `recipes/new-recipe.yml` and change the words. A line in `ingredients` that ends with a colon becomes a heading. Put her own remarks in `notes`.
3. Run `pip install pyyaml pillow` once, then `python3 build.py`.
4. Commit and push. GitHub Pages serves the `docs/` folder.

Optional lines in a recipe file: `cook_time`, `servings`, `photos: [page-one, page-two]` (when the photo has another name, is shared by two recipes, or there is more than one page), `notes`, `cake_mix_note: true` (adds the note on box sizes from `site.yml`), `no_bake: true`, `cover: true` (its page is the picture at the top of the site), and `title_crop: [left, top, width, height]`, which picks the strip of handwriting shown on the first page (keep it five times as wide as it is tall).

The site title, intro and address are in `site.yml`. The build copies only the pixels of each photo, so location and camera details are never published from `docs/`. Clean any photo you add to `photos/` too, because that folder is public in the repository.

A recipe goes in the group named in its `categories`. The groups and their colors are in `site.yml`.

Photos of her on the first page are listed under `family_photos` in `site.yml`, with the files in `photos/family/`.
