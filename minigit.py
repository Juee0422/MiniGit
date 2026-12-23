
# ==========================================
# MiniGit - A Version Control System
# ==========================================

# 1. IMPORTS

import os
import sys
import hashlib
import json


# 2. INITIALIZE REPOSITORY

def initialize_repository():

    os.makedirs(".minigit/objects", exist_ok=True)
    os.makedirs(".minigit/commits", exist_ok=True)
    os.makedirs(".minigit/refs", exist_ok=True)

    if not os.path.exists(".minigit/HEAD"):
        with open(".minigit/HEAD", "w") as file:
            file.write("main")

    print("MiniGit repository initialized!")


# 3. HASH FILE CONTENTS

def hash_file(filename):

    with open(filename, "rb") as file:
        content = file.read()

    file_hash = hashlib.sha256(content).hexdigest()

    return content, file_hash


# 4. STORE FILE CONTENTS

def store_object(content, file_hash):

    object_path = os.path.join(
        ".minigit",
        "objects",
        file_hash
    )

    if not os.path.exists(object_path):

        with open(object_path, "wb") as file:
            file.write(content)


# 5. ADD FILE TO STAGING AREA

def add_file(filename):

    if not os.path.isdir(".minigit"):
        print("Error: Not a MiniGit repository.")
        return

    if not os.path.isfile(filename):
        print(f"Error: File '{filename}' not found.")
        return

    content, file_hash = hash_file(filename)

    store_object(content, file_hash)

    index_path = ".minigit/index"

    # Load existing staging information
    if os.path.exists(index_path):

        with open(index_path, "r") as index:
            staged_files = json.load(index)

    else:
        staged_files = {}

    # Update the file's hash
    staged_files[filename] = file_hash

    # Save updated staging information
    with open(index_path, "w") as index:
        json.dump(staged_files, index, indent=4)

    print(f"File '{filename}' added successfully!")
    print(f"Hash: {file_hash}")

def status():

    print("Checking MiniGit status...")

    index_path = ".minigit/index"

if os.path.exists(index_path):
    with open(index_path, "r") as index:
        staged_files = json.load(index)
else:
    staged_files = {}
    
    files = os.listdir(".")

    for item in files:
        if item != ".git" and item != ".minigit" and os.path.isfile(item):
            print(item)
# 6. COMMAND LINE INTERFACE

def main():

    if len(sys.argv) < 2:
        print("Usage: python3 minigit.py <command>")
        return

    command = sys.argv[1]

    if command == "init":

        initialize_repository()

    elif command == "add":

        if len(sys.argv) < 3:
            print("Usage: python3 minigit.py add <filename>")
            return

        filename = sys.argv[2]

        add_file(filename)
    elif command == "status":

        status()
    else:

        print(f"Unknown command: {command}")


# 7. START THE PROGRAM

if __name__ == "__main__":
    main()

    

