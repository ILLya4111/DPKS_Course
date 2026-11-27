import sys
from gui import App
from tests import run_tests, new_feature_tests, shortest_route_regression_tests

if __name__ == "__main__":
    if "--test" in sys.argv:
        run_tests()
        new_feature_tests()
        shortest_route_regression_tests()
    else:
        App().mainloop()
