# Bradley-Terry ranking: every sample i gets a strength p_i, and
#     P(i is preferred over j) = p_i / (p_i + p_j).
# The strengths are fitted to all votes at once, so (unlike Elo) the order of votes doesn't matter.
#
# Fitting uses the standard MM update (Hunter, 2004):
#     p_i  <-  W_i / sum_j ( n_ij / (p_i + p_j) )
# where W_i is i's (weighted) wins and n_ij the (weighted) comparisons between i and j.
#
# A phantom "average sample" with strength fixed at 1 plays one virtual win and one virtual loss
# against everyone. That keeps strengths finite when someone wins or loses every vote, and pins
# the scale: p_i / (p_i + 1) is then "chance to beat an average sample".


def fit(items: list, wins: dict, iterations: int = 500, tolerance: float = 1e-9) -> dict:
    """items: ids. wins: {(winner, loser): weighted count}. Returns {id: strength}."""
    PHANTOM = object()
    w = dict(wins)
    for i in items:
        w[(i, PHANTOM)] = w.get((i, PHANTOM), 0) + 1.0
        w[(PHANTOM, i)] = w.get((PHANTOM, i), 0) + 1.0
    everyone = list(items) + [PHANTOM]
    total_wins = {i: sum(v for (a, _), v in w.items() if a == i) for i in everyone}
    games = {}
    for (a, b), v in w.items():
        games[(a, b)] = games.get((a, b), 0) + v
        games[(b, a)] = games.get((b, a), 0) + v
    p = {i: 1.0 for i in everyone}
    for _ in range(iterations):
        biggest_change = 0.0
        for i in items:   # the phantom stays at 1
            denom = sum(n / (p[i] + p[j]) for (a, j), n in games.items() if a == i)
            new = total_wins[i] / denom if denom else p[i]
            biggest_change = max(biggest_change, abs(new - p[i]))
            p[i] = new
        if biggest_change < tolerance:
            break
    return {i: p[i] for i in items}


def chance_vs_average(strength: float) -> float:
    return strength / (strength + 1.0)
