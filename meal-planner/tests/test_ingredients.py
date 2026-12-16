from meal_planner import ingredients as ing


def test_normalize():
    assert ing.normalize("2 Tomatoes") == "tomato"
    assert ing.normalize("500 g of Cherries") == "cherry"
    assert ing.normalize("  Fresh   Basil ") == "fresh basil"
    assert ing.normalize("glass") == "glass"


def test_matches_subset_both_ways():
    assert ing.matches("cheddar", "cheddar cheese")
    assert ing.matches("Eggs", "egg")
    assert not ing.matches("chicken", "beef")


def test_missing_skips_staples_pantry_and_duplicates():
    needed = ["chicken thighs", "Salt", "soy sauce", "Soy sauces", "olive oil", "courgettes"]
    assert ing.missing(needed, ["chicken thighs", "courgette"]) == ["soy sauce"]


def test_pantry_used():
    used = ing.pantry_used(["courgettes", "eggs"], ["courgette", "rice", "eggs"])
    assert used == {"courgette", "eggs"}
