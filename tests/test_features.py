from features import check_taxon, suggest_other_groups

insect = dict(legs=6, antennae=2, regions="3", wings="elytra", leg_pairs="na", clarity="high")
assert all(s == "match" for s, _ in check_taxon("Insecta", insect))
assert all(s == "match" for s, _ in check_taxon("Coleoptera", insect))
assert suggest_other_groups(insect) is None

spider = dict(legs=8, antennae=0, regions="2", wings="none", leg_pairs="na", clarity="high")
assert any(s == "conflict" for s, _ in check_taxon("Insecta", spider))
assert "arachnid" in suggest_other_groups(spider)

centipede = dict(legs=13, antennae=2, regions="many", wings="none", leg_pairs="one", clarity="high")
assert "centipede" in suggest_other_groups(centipede)

# Hidden legs shouldn't count as a conflict; an extra leg should
assert check_taxon("Insecta", dict(legs=4, clarity="high"))[0][0] == "unknown"
assert check_taxon("Insecta", dict(legs=8, clarity="high"))[0][0] == "conflict"
assert check_taxon("Insecta", dict(legs=8, clarity="low"))[0][0] == "unknown"
# Butterfly front legs are reduced, so 4 legs fits Nymphalidae
assert check_taxon("Nymphalidae", dict(legs=4, clarity="high"))[0][0] == "match"
assert check_taxon("Unknown genus", insect) == []

print("feature tests passed")
