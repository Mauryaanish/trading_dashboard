import sys
import os
import importlib

def import_test_from_folder(folder_name):
    """
    Dynamically imports the test.py file from the specified folder.
    
    Args:
    - folder_name (str): The folder name from which to import the test module.
    
    Returns:
    - module: The imported module (test).
    """
    # Construct the path to the specified folder
    folder_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', folder_name))
    
    # Print sys.path before modifying it
    print(f"Before modifying sys.path: {sys.path}")
    
    # Add the folder to sys.path to allow importing from it
    sys.path.insert(0, folder_path)

    # Print sys.path after modifying it
    print(f"After adding folder path: {sys.path}")

    # Try importing the 'test' module from the specified folder
    try:
        # Import the 'test' module
        if 'test' in sys.modules:
            del sys.modules['test']  # Remove the cached module if it exists
        import test
        print(f"Successfully imported 'test' from {folder_name}")
        
        # Reload the module to make sure we get the latest one
        importlib.reload(test)
        
        return test
    except ModuleNotFoundError:
        print(f"Error: Could not find 'test.py' in {folder_name}")
        return None
    finally:
        # Clean up by removing the folder from sys.path after import
        sys.path.pop(0)
        # Print sys.path after cleanup
        print(f"After cleanup: {sys.path}")

# Example usage:
# Import test from ZN_Momentum_5
test_momentum = import_test_from_folder('algo_test')
if test_momentum:
    # Use functions or classes from the test module
    print(test_momentum)

# # Import test from ZB_Breakout_15
# test_breakout = import_test_from_folder('ZB_Breakout_15')
# if test_breakout:
#     # Use functions or classes from the test module
#     print(test_breakout)

# # Import test from ZN_Trend_60
# test_trend = import_test_from_folder('ZN_Trend_60')
# if test_trend:
#     # Use functions or classes from the test module
#     print(test_trend)
