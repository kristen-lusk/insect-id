# Measuring and improving accuracy

Two parts: **A. the benchmark** (how often is the app right on photos you know the answer to?)
and **B. regions** (limit the answer to insects found where you are, and switch region in the app).

---

## Part A: Benchmark with about 30 photos

### 1. Choose photos with answers you are sure of

- Each photo needs a **confirmed** identification. Good sources: insects you have had identified by an expert,
  observations confirmed by the community on iNaturalist ("Research Grade"), or BugGuide identifications.
- **Prefer your own photos.** BioCLIP was trained on large collections of labeled photos, which include
  iNaturalist-style images. If you test on photos from the internet, some may have been part of its training,
  which makes the app look better than it will be on a new insect.
- Include variety: common and uncommon insects, sharp and blurry photos, different angles, beetles and flies and bugs, and a few
  that you think will be hard (your tortoise beetle). Test the kinds of photos you will actually take outdoors.
- Check the license of any photo you download.

### 2. Put the photos in a folder

On a Mac, make a folder (for example `insect_test` on your Desktop) and put the photos in it.
iPhone photos are often **HEIC** files, which the app can't read. Convert them to JPEG first:

    sips -s format jpeg ~/Desktop/insect_test/*.HEIC --out ~/Desktop/insect_test

(or export from the Photos app as JPEG).

### 3. Create the answer sheet

In Terminal, with your virtual environment active and inside the project folder:

    python make_truth_template.py ~/Desktop/insect_test truth.csv

This lists every photo in `truth.csv`. Open it in Numbers or Excel and fill in the columns:

    filename,order,family,genus,species
    colorado_potato_beetle.jpg,Coleoptera,Chrysomelidae,Leptinotarsa,Leptinotarsa decemlineata
    water_strider.jpg,Hemiptera,Gerridae,,

- Use **scientific names**, spelled the way iNaturalist or BugGuide spells them. Look them up there if you only know the common name.
- **Leave a cell blank** if you aren't sure. Only the ranks you fill in are scored, so a photo identified only to family is still useful.
- Species must be the full two-word name.
- **Taxa with more than one valid classification:** list acceptable alternatives separated by `|`, and either one counts
  as correct. For example, carrion beetles were traditionally family Silphidae, but some current classifications place them in
  Staphylinidae: `Coleoptera,Silphidae|Staphylinidae,Nicrophorus,Nicrophorus americanus`. The same works for genus or species,
  for example when a species has been moved to a new genus.
- **Get each answer from the photo itself** (its iNaturalist or BugGuide page, or the person who identified it), not from
  general facts about the common name. For example, "false bombardier beetle" is a different group from the true bombardier
  beetles, so a genus taken from the common name could be wrong for that photo.
- Save as **CSV** (Numbers: File → Export To → CSV).

### 4. Run it

    python benchmark.py ~/Desktop/insect_test truth.csv

The first run takes several minutes because the model loads; after that it takes a few seconds per photo.
Options: `--single-view` (turn off the zoomed/mirrored views), `--model v1`, `--no-insect-filter`,
`--region-file regions/california.txt`, `--out results.csv`.

### 5. Read the report

Example (numbers are made up, to show the layout):

    RANKING QUALITY (ignores the confidence threshold)
      rank    photos    top1    top5
      order       30     97%    100%
      family      28     82%     93%
      genus       25     56%     80%
      species     18     33%     50%

    WHEN THE APP COMMITS TO A RANK (by confidence threshold)
      genus:
        threshold 40%: commits 52% (13/25), right 85%
        threshold 60%: commits 32% (8/25), right 100%

- **top1 / top5**: how often the true answer was the model's first choice, or among its first five. A big gap
  between them means the right answer is often *close*, and the candidate list in the app will help you.
- **commits / right**: at each confidence threshold, how often the app names that rank, and how often it is correct
  when it does. Choose the lowest threshold where "right" is still as high as you need (say 80 to 90 percent).
  That is your data-based setting for the slider.
- **Confident errors** (listed under the report): photos where the app committed and was wrong. Look at these
  first. They show which look-alikes the model confuses.
- `benchmark_results.csv` lists every photo with the app's answer and its top three genus guesses.

With only 30 photos the numbers are rough (a few photos can move a percentage a lot), but they are enough to see
patterns and to compare settings.

### 6. Experiments worth trying

Run the benchmark again with one thing changed and compare the reports:

- `--single-view`: is multi-view analysis actually helping?
- `--model v1`: how much accuracy does the smaller model lose?
- `--region-file regions/california.txt`: does the regional filter help on photos from that region? (Part B)

---

## Part B: Regions

### What it does

The model normally chooses among every insect it knows worldwide. A **region** limits the choice to insects recorded in a
place, so a beetle photographed in Maryland competes with Maryland genera, not with look-alikes from another continent.

You pick the region from the **Region dropdown** in the app's sidebar and can switch at any time, even between photos
(California, then Maryland, then Yellowstone). **Everywhere (all insects)** turns the filter off. Changing the
region re-runs the current photo with the new list.

### Build a region list (needs internet, run once per place)

    python build_region.py "California"
    python build_region.py "Maryland"
    python build_region.py "Wyoming"
    python build_region.py "Yellowstone National Park" --name yellowstone

If several places match a name, the script shows a numbered list and asks you to choose. For a spot that is not an
official iNaturalist place, give a point and a radius in km instead:

    python build_region.py --lat 44.43 --lng -110.59 --radius 40 --name yellowstone_area

The result is saved in the `regions/` folder, for example `regions/california.txt`, and appears in the dropdown
(refresh the page). A large state can take several minutes because the script pauses between requests to respect
iNaturalist's rate limit. Rebuild a list whenever you want it refreshed.

You can also make your own file: plain text with one scientific name per line, or a CSV with a `scientificName`,
`species`, `genus` or `family` column (for example a species-list export from GBIF). There is also an
"Upload my own list..." option in the dropdown for one-off lists.

### How matching works

The app matches by **genus and family**. If Chrysomelidae or the genus *Cassida* is on the list, every labeled species in it
is kept. That avoids problems when species names change or the model doesn't cover every species.

### Limits to keep in mind

- Lists come from what people have *recorded*. Rare, small, or seldom-photographed insects may be missing, and so may
  newly arrived species. If a result looks wrong, switch to **Everywhere** and compare.
- iNaturalist returns at most 10,000 records per query. The script queries each major order separately and combines
  them, which covers most places, but a very rich region might still have gaps.
- A region only helps if the true genus is in the model's label set at all. Use the **genus lookup** in the app's Debug panel.
- The list should match where the photo was taken. Choose a bigger area (the whole state) if you're unsure, or a
  park-sized list when you're in the park. National parks often sit near state borders, so a state list can miss some of the park's insects.
- Always test whether it helps: run the benchmark with and without `--region-file` on photos from that place.
