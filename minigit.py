
# MiniGit - A Version Control System

import os
import sys


def initialize_repository():

    # Check whether a MiniGit repository already exists
    if os.path.exists(".minigit"):
        print("MiniGit repository already exists!")
        return

    # Create the main repository folder
    os.mkdir(".minigit")

    # Create folders for storing repository data
    os.mkdir(".minigit/objects")
    os.mkdir(".minigit/commits")
    os.mkdir(".minigit/refs")

    # Create the HEAD file
    with open(".minigit/HEAD", "w") as file:
        file.write("main")

    print("Initialized empty MiniGit repository!")


def main():

    # Check whether a command was provided
    if len(sys.argv) < 2:
        print("Usage: python3 minigit.py <command>")
        return

    # Get the command entered by the user
    command = sys.argv[1]

    # Execute the appropriate function
    if command == "init":
        initialize_repository()

    else:
        print(f"Unknown command: {command}")


# Start the program
if __name__ == "__main__":
    main()
