
# Open test.txt in binary read mode

with open("test.txt", "rb") as file:

    content = file.read()

# Display the contents
print(content)

# Display the data type
print(type(content))


# Save the binary contents into another file

with open("copy.txt", "wb") as file:

    file.write(content)

print("File copied successfully!")
