import subprocess
import argparse

# Parse command-line arguments
parser = argparse.ArgumentParser(description="Run run_runner.sh with dynamic quantity")
parser.add_argument("--quantity", type=int, required=True, help="Number of quantity to trade")
args = parser.parse_args()

# Define the path to run_runner.sh
# script_path = "/home/eanand/ean/fi_trading/ZN_Momentum_5/run_runner.sh"

# Scirpt path for live
script_path = "/home/ubuntu/fi_trading/ZN_Momentum_5/run_runner.sh"

# Build the command with dynamic quantity
command = [script_path, str(args.quantity)]

print("Executing command:", " ".join(command))

# Run the shell script
process = subprocess.Popen(command)