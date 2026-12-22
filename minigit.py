import os 
import sys

def initialize_repository():
    
    if os.path.exists(".minigit"):
        print("MiniGit repository already exists!")
        return
    
    os.mkdir(".minigit")

    os.mkdir(".minigit/objects")
    os.mkdir(".minigit/commits")
    os.mkdir(".minigit/refs")

    with open(".minigit/HEAD","w") as file:
        file.write("main")

    print("Initialized empty MiniGit repository!")

def main():

    if len(sys.argv)<2:
        print("Usage: python3 minigit.py <commands>")
        return
    
    command = sys.argv[1]

    if command == "init":
        initialize_repository()

    else:
        print(f"Unknown command: {command}")


if __name__ == "__main__":
    main()
