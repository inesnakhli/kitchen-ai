import csv
import json

from recipe_chat.ingest import parse_markdown, sample_recipenlg


def test_sample_file_parses(recipes):
    assert len(recipes) == 12
    frittata = recipes[0]
    assert frittata.title == "Courgette and feta frittata"
    assert frittata.ingredients[:2] == ["2 courgettes", "6 eggs"]
    assert frittata.directions[0].startswith("Grate the courgettes")
    assert len({r.id for r in recipes}) == 12


def test_recipe_without_ingredients_is_skipped():
    assert parse_markdown("# Just a title\nSome text\n") == []


def test_recipenlg_reservoir_sample(tmp_path):
    path = tmp_path / "full_dataset.csv"
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["", "title", "ingredients", "directions", "link", "source", "NER"])
        for i in range(100):
            w.writerow([i, f"Dish {i}", json.dumps([f"ing {i}"]), json.dumps(["cook"]), f"x.com/{i}", "Gathered", "[]"])
        w.writerow([100, "Broken", "not json", "[]", "", "", ""])
    a = sample_recipenlg(path, limit=10, seed=1)
    b = sample_recipenlg(path, limit=10, seed=1)
    assert len(a) == 10 and [r.title for r in a] == [r.title for r in b]
    assert a[0].ingredients and a[0].source.startswith("x.com/")
