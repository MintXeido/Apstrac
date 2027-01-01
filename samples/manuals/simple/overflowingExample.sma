
str, myOverflowingDataExample1, {overflowingEntry1, overflowingEntry2, overflowingEntry3};

int, myOverflowingDataExample1, 3;

// In theory, it would cause the integer to merge with the string.
// This works with any kind of combination of data types, but it is not recommended to do so unless you are sure of what you are doing.
// It is better to keep data types separate for clarity and maintainability.