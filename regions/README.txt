Put region lists here (one .txt or .csv file per region). Each file appears in the app's
Region dropdown, named after the file (california.txt -> "california").

Build one automatically (needs internet):
    python build_region.py "California"
    python build_region.py "Yellowstone National Park" --name yellowstone

Or save your own: one scientific name per line (species, genus or family).
