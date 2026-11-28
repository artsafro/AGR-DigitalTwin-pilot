from run_side_rank import side_rank


def test_distinct_sides_not_top_walls():
    scores = {'w1': .9, 'w2': .8, 'w3': .7, 'w4': .6, 'w5': .4}
    sides = dict(w1=90, w2=90, w3=90, w4=180, w5=270)
    result = side_rank(scores, sides, 180)
    assert result == {'scores': {90: .9, 180: .6, 270: .4}, 'options': [90, 180], 'rank': [2, 2]}
    assert result == side_rank(dict(reversed(list(scores.items()))), sides, 180)


def test_tie_across_cutoff_opens_question():
    result = side_rank({'a': .8, 'b': .5, 'c': .5 + 1e-13}, {'a': 0, 'b': 90, 'c': 180}, 90)
    assert result['options'] == []
    assert result['rank'] == [2, 3]


def test_missing_evidence_is_not_ranked():
    assert side_rank({'a': -1, 'b': 0, 'c': float('nan')}, {'a': 0, 'b': 90, 'c': 180}, 90) == {
        'scores': {}, 'options': [], 'rank': None,
    }
