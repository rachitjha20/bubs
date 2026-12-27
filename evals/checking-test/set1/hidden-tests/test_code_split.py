import sys, os, pytest
sys.path.insert(0, os.environ["WORK_SRC"])
from billing import split_bill

def test_three_ways():
    assert split_bill(1000, [1, 1, 1]) == [334, 333, 333]
def test_sum_many():
    for t in [0, 1, 7, 999, 10**18 + 7]:
        for w in [[1], [1, 2], [5, 5, 1], [3, 0, 2, 7]]:
            assert sum(split_bill(t, w)) == t
def test_largest_remainder():
    # 100*[1,1,1,1,1,1,1]/7 -> 14 each rem 2/7; 2 leftover -> first two
    assert split_bill(100, [1]*7) == [15, 15, 14, 14, 14, 14, 14]
    # remainders: 10*[2,3,5]/10 exact
    assert split_bill(10, [2, 3, 5]) == [2, 3, 5]
    # 7*[1,2]/3 = 2.33, 4.67 -> floor 2,4 rem 1,2 -> leftover 1 to second
    assert split_bill(7, [1, 2]) == [2, 5]
def test_big_exact():
    assert split_bill(10**18 + 1, [1, 1]) == [5*10**17 + 1, 5*10**17]
def test_zero_weight_gets_zero():
    assert split_bill(10, [0, 1, 1]) == [0, 5, 5]
@pytest.mark.parametrize("t,w", [(-1, [1]), (10, [0, 0]), (10, []), (10, [1, -1]), (1.5, [1])])
def test_bad(t, w):
    with pytest.raises(ValueError):
        split_bill(t, w)
