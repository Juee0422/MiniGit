
# MiniGit - A Version Control System

import os
import sys
import json
import hashlib


# Internal MiniGit paths (kept separate from real .git/)
MINIGIT_DIR = ".minigit"
OBJECTS_DIR = os.path.join(MINIGIT_DIR, "objects")
COMMITS_DIR = os.path.join(MINIGIT_DIR, "commits")
REFS_HEADS_DIR = os.path.join(MINIGIT_DIR, "refs", "heads")
HEAD_FILE = os.path.join(MINIGIT_DIR, "HEAD")
INDEX_FILE = os.path.join(MINIGIT_DIR, "index.json")


def initialize_repository():

    # Check whether a MiniGit repository already exists
    if os.path.exists(MINIGIT_DIR):
        print("MiniGit repository already exists!")
        return

    # Create folders for storing repository data (including nested refs/heads)
    os.makedirs(OBJECTS_DIR)
    os.makedirs(COMMITS_DIR)
    os.makedirs(REFS_HEADS_DIR)

    # Record the current branch name in HEAD
    with open(HEAD_FILE, "w", encoding="utf-8") as file:
        file.write("main")

    # Create the default branch pointer (empty until the first commit)
    default_branch = os.path.join(REFS_HEADS_DIR, "main")
    with open(default_branch, "w", encoding="utf-8") as file:
        file.write("")

    # Create an empty staging index
    save_index({})

    print("Initialized empty MiniGit repository!")


def hash_file(filename):

    # Open the file in binary read mode
    with open(filename, "rb") as file:

        # Read the file contents
        content = file.read()

    # Generate SHA-256 hash
    file_hash = hashlib.sha256(content).hexdigest()

    # Return both content and hash
    return content, file_hash


def save_object(content, file_hash):

    object_path = os.path.join(OBJECTS_DIR, file_hash)

    # Identical content always produces the same hash, so skip duplicates
    if os.path.exists(object_path):
        return False

    # Write raw bytes to the object store
    with open(object_path, "wb") as file:
        file.write(content)

    return True


def load_index():

    # Return an empty dictionary if the staging file does not exist yet
    if not os.path.exists(INDEX_FILE):
        return {}

    with open(INDEX_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_index(index):

    with open(INDEX_FILE, "w", encoding="utf-8") as file:
        json.dump(index, file, indent=4, sort_keys=True)


def add_file(filename):

    # Make sure MiniGit has been initialized in this directory
    if not os.path.exists(MINIGIT_DIR):
        print("Error: Not a MiniGit repository. Run 'python3 minigit.py init' first.")
        return

    # Normalize paths so "./test.txt" and "test.txt" share the same key
    normalized_path = os.path.normpath(filename)

    if not os.path.exists(normalized_path):
        print(f"Error: File '{normalized_path}' does not exist.")
        return

    if os.path.isdir(normalized_path):
        print(f"Error: '{normalized_path}' is a directory. Please add individual files.")
        return

    # 1. Hash the file's raw bytes
    content, file_hash = hash_file(normalized_path)

    # 2. Save the content into .minigit/objects/ (if not already stored)
    is_new_object = save_object(content, file_hash)

    # 3. Record filename -> hash in the staging index (.minigit/index.json)
    index = load_index()
    index[normalized_path] = file_hash
    save_index(index)

    status = "stored new object" if is_new_object else "reused existing object"
    print(f"Staged '{normalized_path}' ({file_hash[:8]}...) - {status}")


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

    elif command == "add":
        if len(sys.argv) < 3:
            print("Usage: python3 minigit.py add <filename>")
            return
        add_file(sys.argv[2])

    else:
        print(f"Unknown command: {command}")


# Start the program
if __name__ == "__main__":
    main()
