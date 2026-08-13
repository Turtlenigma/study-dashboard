"""Claude-authored Informatik 1 exercises (week-relevant, from the slides).

Exercises are written by Claude (read the week's slides → author here), NOT the
local LLM — which only GRADES (generate.grade_cpp). Each week respects the
construct progression (only what's been taught by that week). Run to (re)write
data/informatik/informatik1/week{n}.json. Extend WEEKS as more weeks are authored.

Tuple format: (kind, question, code, answer, solution)
  kind: write | complete | output | eval | concept
"""
import json
from pathlib import Path

DATA = Path(__file__).parent / "data" / "informatik" / "informatik1"
TITLES = {
    2: "Integers, Integer Operations and Expressions",
    3: "Boolean Expressions, For-loops, Debugging",
    4: "Chars, Intro to Floats/Double, Expressions",
    5: "Content Review, Functions, Floating Point Numbers",
    6: "Pre- and Postconditions, Quiz",
    7: "Vectors, References and Const Types",
    8: "2D Vectors, Strings and Recursion",
    9: "Structs and Operator Overloading",
    10: "Classes and Iterators",
    11: "Pointers and Dynamic Memory Allocation",
    12: "Rule of Three, Cursed Pointer Stuff and Smart Pointers",
    13: "Arrays, Pointer Arithmetic, Overview",
}

WEEKS = {
# ── Week 2: signed/unsigned int, binary/hex, two's complement, /, %, ++, l/r-values
#    (no bool, no loops, no functions yet — main + cin/cout + integer arithmetic only)
2: [
 ("eval", "Convert the decimal number 45 to its binary representation.", "",
  "101101", "45 = 32+8+4+1 = 0b101101."),
 ("eval", "What is the decimal value of the binary number 0b110110?", "",
  "54", "32+16+4+2 = 54."),
 ("eval", "What is the decimal value of the hexadecimal literal 0x2F?", "",
  "47", "2*16 + 15 = 47."),
 ("output", "What does this code print?", "int a = 17, b = 5;\nstd::cout << a / b << \" \" << a % b;",
  "3 2", "Integer division 17/5 = 3 (remainder dropped); 17 % 5 = 2."),
 ("output", "What does this code print?", "int x = 3;\nstd::cout << x++ << \" \" << x;",
  "3 4", "Post-increment returns the old value (3), then x becomes 4."),
 ("output", "What does this code print?", "unsigned int u = 0;\nstd::cout << u - 1;",
  "4294967295", "An unsigned int can't be negative; 0-1 wraps around to the maximum, 2^32 - 1."),
 ("write", "Write a program that reads two integers a and b from standard input and prints their "
  "sum, difference and product, separated by spaces.", "",
  "int a, b;\nstd::cin >> a >> b;\nstd::cout << a + b << \" \" << a - b << \" \" << a * b;",
  "Read both with std::cin, then print the three expressions separated by spaces."),
 ("write", "Write a program that reads an integer n and prints only its last two decimal digits "
  "(i.e. n modulo 100).", "",
  "int n;\nstd::cin >> n;\nstd::cout << n % 100;",
  "n % 100 keeps the remainder after dividing by 100 = the last two digits."),
 ("complete", "Fill in the blank so avg holds the integer average of a and b.",
  "int a = 10, b = 20;\nint avg = ______;\nstd::cout << avg;",
  "(a + b) / 2", "avg = (a + b) / 2; here (10+20)/2 = 15."),
 ("concept", "What is the difference between an l-value and an r-value?", "",
  "An l-value refers to a storage location (an object you can assign to, like a variable); "
  "an r-value is just a value that has no address (like a literal or the result of a+b).",
  "Rule of thumb: an l-value can appear on the LEFT of an assignment, an r-value cannot."),
],
# ── Week 3: bool, relational + logical operators, short-circuit, De Morgan, for-loops
#    (compound assignment += not introduced yet → use sum = sum + i)
3: [
 ("output", "What does this code print?", "std::cout << (5 <= 5) << \" \" << (3 > 7);",
  "1 0", "A bool prints as 1 (true) or 0 (false): 5<=5 is true, 3>7 is false."),
 ("output", "What does this code print?", "bool a = true, b = false;\nstd::cout << (a && b) << (a || b) << (!a);",
  "010", "a&&b = false (0), a||b = true (1), !a = false (0)."),
 ("output", "What does this code print?", "int x = 5;\nbool r = (x < 3) && (++x > 0);\nstd::cout << r << \" \" << x;",
  "0 5", "x<3 is false, so && short-circuits: the right side (++x) is never evaluated, x stays 5."),
 ("eval", "Rewrite the expression !(a && b) using De Morgan's law.", "",
  "!a || !b", "!(a && b) is equivalent to (!a || !b)."),
 ("concept", "Explain what short-circuit evaluation means for the || (OR) operator.", "",
  "If the left operand of || is already true, the right operand is not evaluated at all "
  "(the whole expression is already true).",
  "Same idea for &&: if the left side is false, the right side is skipped."),
 ("write", "Write a for-loop that prints the integers from 1 to 10, each on its own line.", "",
  "for (int i = 1; i <= 10; i++) {\n    std::cout << i << \"\\n\";\n}",
  "A standard counting for-loop from 1 to 10."),
 ("write", "Write a program that reads an integer n and uses a for-loop to print the sum of all "
  "integers from 1 to n.", "",
  "int n;\nstd::cin >> n;\nint sum = 0;\nfor (int i = 1; i <= n; i++) {\n    sum = sum + i;\n}\nstd::cout << sum;",
  "Accumulate sum = sum + i across the loop, then print it."),
 ("complete", "Fill in the loop condition so it prints 2 4 6 8 10.",
  "for (int i = 2; ______; i = i + 2) {\n    std::cout << i << \" \";\n}",
  "i <= 10", "Stop once i passes 10, stepping by 2."),
 ("output", "What does this code print?", "for (int i = 0; i < 4; i = i + 1) {\n    std::cout << i;\n}",
  "0123", "i runs 0,1,2,3 (stops when i reaches 4), printed with no separator."),
 ("eval", "Is the expression (4 > 2) || (1 == 0) true or false?", "",
  "true", "4>2 is true, so the OR is true (and short-circuits before checking the right side)."),
],
# ── Week 4: chars (ASCII, 'A'=65), char arithmetic, float/double, precision, float == danger
4: [
 ("output", "What does this code print?", "char letter = 66;\nstd::cout << letter;",
  "B", "A char initialised with 66 holds the character whose ASCII code is 66, which is 'B'."),
 ("output", "What does this code print?", "std::cout << ('A' + 1);",
  "66", "In arithmetic a char converts to its ASCII int: 'A' is 65, so 'A'+1 = 66 (printed as a number)."),
 ("output", "What does this code print?", "std::cout << ('a' < 'b');",
  "1", "'a' (97) < 'b' (98) is true, printed as 1."),
 ("eval", "The ASCII code of 'A' is 65. What integer does the expression 'D' - 'A' evaluate to?", "",
  "3", "'D' is 68, 'A' is 65, so 'D' - 'A' = 3."),
 ("concept", "Why is it a bad idea to compare two floats with == ?", "",
  "Floats store real numbers with limited (binary) precision, so values that are mathematically "
  "equal can differ by a tiny amount in memory, making == give false unexpectedly.",
  "Compare with a small tolerance (|a - b| < epsilon) instead."),
 ("write", "Write a program that reads a single character and prints its ASCII code as an integer.", "",
  "char c;\nstd::cin >> c;\nint code = c;\nstd::cout << code;",
  "Assigning a char to an int gives its ASCII code; print that."),
 ("write", "Write a program that reads a lowercase letter and prints the corresponding uppercase "
  "letter. (Hint: a lowercase letter's ASCII code is 32 more than the uppercase one.)", "",
  "char c;\nstd::cin >> c;\nchar upper = c - 32;\nstd::cout << upper;",
  "Subtract 32 from the char to shift from lowercase to uppercase in ASCII."),
 ("complete", "Fill in the blank so letter stores 'B' using its ASCII number.",
  "char letter = ______; // store 'B' via its ASCII code\nstd::cout << letter;",
  "66", "'B' has ASCII code 66."),
 ("output", "What does this code print?", "double x = 1.5, y = 2.0;\nstd::cout << x * y;",
  "3", "1.5 * 2.0 = 3 (printed as 3)."),
 ("eval", "What value does the floating-point literal 2.5e-1 represent?", "",
  "0.25", "2.5e-1 means 2.5 * 10^-1 = 0.25."),
],
# ── Week 5: functions, compound assignment (+=,%=), assert, floating point representation
#    (loops, bool, char, float all available now)
5: [
 ("write", "Write a function  int square(int x)  that returns the square of x.", "",
  "int square(int x) {\n    return x * x;\n}",
  "Return x * x from the function."),
 ("write", "Write a function  int max2(int a, int b)  that returns the larger of its two arguments.", "",
  "int max2(int a, int b) {\n    if (a > b) return a;\n    else return b;\n}",
  "Compare a and b and return the larger; either an if/else or the conditional ?: is fine."),
 ("complete", "Complete the function body so it returns the product of a and b.",
  "int product(int a, int b) {\n    ______\n}",
  "return a * b;", "A single return statement: return a * b;"),
 ("output", "What does this program print?",
  "int twice(int n) { return 2 * n; }\nint main() {\n    std::cout << twice(twice(3));\n}",
  "12", "Inner twice(3) = 6, outer twice(6) = 12."),
 ("output", "What does this code print?", "int a = 10;\na += 5;\na *= 2;\nstd::cout << a;",
  "30", "a += 5 -> 15, then a *= 2 -> 30."),
 ("concept", "What three parts make up a C++ function's header (signature)?", "",
  "The return type, the function name, and the parameter list (the types and names of its parameters).",
  "e.g. in  int square(int x)  -> return type int, name square, one int parameter x."),
 ("concept", "What does the statement  assert(a % 2 == 0);  do?", "",
  "At runtime it checks the condition; if a is not even (the condition is false) the program "
  "stops with an assertion error, otherwise it continues normally.",
  "assert is used to enforce an assumption you expect to always hold."),
 ("eval", "What is the value of x after:  int x = 7; x %= 3;", "",
  "1", "x %= 3 sets x = x % 3 = 7 % 3 = 1."),
 ("write", "Write a function  int sum_to(int n)  that returns the sum of all integers from 1 to n "
  "using a loop.", "",
  "int sum_to(int n) {\n    int s = 0;\n    for (int i = 1; i <= n; i++) {\n        s += i;\n    }\n    return s;\n}",
  "Accumulate the sum in a loop, then return it."),
 ("concept", "Why can  0.1 + 0.2  fail to exactly equal  0.3  when stored in a double?", "",
  "0.1, 0.2 and 0.3 have no exact finite binary representation, so each is stored as a tiny "
  "approximation; the sum of the approximations differs slightly from the stored 0.3.",
  "This is why you never compare floating-point values with ==."),
],
# ── Week 6: pre- and postconditions, assert, reasoning about what a function does
6: [
 ("concept", "In your own words: what is a function's PRECONDITION?", "",
  "A precondition states the rules the inputs must satisfy for the function to work correctly "
  "(what the caller must guarantee).",
  "e.g. 'a must be even' — the function is not required to behave if it's violated."),
 ("concept", "What is a function's POSTCONDITION?", "",
  "A postcondition states what the function guarantees about its result/output when the "
  "precondition held.",
  "Good postconditions are as specific as possible about the return value."),
 ("output", "For this function, what does  f(2, 7, 5)  return?",
  "double f(double i, double j, double k) {\n    if (i > j) {\n        if (i > k) return i; else return k;\n    } else {\n        if (j > k) return j; else return k;\n    }\n}",
  "7", "The function returns the maximum of i, j, k; max(2,7,5) = 7."),
 ("concept", "State the postcondition of the function f above (the one with the nested if/else).", "",
  "It returns the largest (maximum) of its three arguments i, j, k.",
  "Reading the branches: it always returns whichever of the three is greatest."),
 ("write", "Write a function  int half(int a)  that returns a / 2, with the PRECONDITION that a is "
  "even — enforce the precondition with assert (remember #include <cassert>).", "",
  "int half(int a) {\n    assert(a % 2 == 0);\n    return a / 2;\n}",
  "assert the precondition (a % 2 == 0), then return a / 2."),
 ("write", "Write a function  bool valid_age(int a)  whose postcondition is: returns true exactly "
  "when a is between 0 and 130 (inclusive).", "",
  "bool valid_age(int a) {\n    return a >= 0 && a <= 130;\n}",
  "Return the boolean expression a >= 0 && a <= 130."),
 ("complete", "Add the precondition check so the function only accepts non-negative input.",
  "// precondition: n >= 0\nint f(int n) {\n    ______\n    return n * n;\n}",
  "assert(n >= 0);", "assert(n >= 0); enforces the stated precondition."),
 ("output", "What does this print?",
  "int g(int x) { return x * x - 1; }\nint main() { std::cout << g(4); }",
  "15", "g(4) = 4*4 - 1 = 15."),
 ("concept", "Why is a function with a very RESTRICTIVE precondition and a vague postcondition "
  "considered poor design?", "",
  "A restrictive precondition makes the function hard to call (few valid inputs), and a vague "
  "postcondition means the caller can't rely on what it returns — so it's barely usable.",
  "Aim for a loose precondition and a precise postcondition."),
 ("eval", "A function has precondition 'a must be even'. Is calling it with a = 7 allowed?", "",
  "No", "7 violates the precondition (it's odd), so the function isn't guaranteed to work "
  "(an assert would fire)."),
],
# ── Week 7: std::vector, init, push_back/pop_back, .at()/[], indexing, references, const
7: [
 ("write", "Write code that creates a  std::vector<int>  of length 5 with every element 0, then "
  "sets the element at index 2 to 9.", "",
  "std::vector<int> v(5, 0);\nv.at(2) = 9;",
  "Construct with (length, value), then assign via .at(2) (or v[2])."),
 ("write", "Write a function  void append42(std::vector<int>& v)  that adds the value 42 to the "
  "end of the vector (note the reference parameter).", "",
  "void append42(std::vector<int>& v) {\n    v.push_back(42);\n}",
  "Take the vector by reference (&) so the change is visible to the caller; push_back(42)."),
 ("output", "What does this print?",
  "std::vector<int> v = {10, 20, 30, 40};\nstd::cout << v.at(0) << \" \" << v.at(3);",
  "10 40", "Indices start at 0, so v.at(0)=10 and v.at(3)=40 (the last element)."),
 ("output", "What does this print?",
  "std::vector<int> v(3, 7);\nv.push_back(1);\nstd::cout << v.size();",
  "4", "Starts length 3, push_back adds one element, so size() is 4."),
 ("concept", "Why is  v.at(i)  preferred over  v[i]  for accessing a vector element?", "",
  ".at(i) does bounds-checking and reports an out-of-range error, while v[i] does not and an "
  "out-of-bounds access is undefined behaviour (e.g. a segmentation fault).",
  "Use .at() for safety, especially while learning."),
 ("concept", "What is the difference between passing a vector by VALUE and by REFERENCE (&)?", "",
  "By value the function gets a copy (changes don't affect the caller, and copying is costly); "
  "by reference (&) it works on the caller's actual vector, so changes persist.",
  "const reference (const T&) avoids the copy but forbids modification."),
 ("complete", "Fill in the blank so the loop prints every element of v, one per line, using bounds-"
  "checked access.",
  "std::vector<int> v = {1, 2, 3};\nfor (int i = 0; i < v.size(); i++) {\n    std::cout << ______ << \"\\n\";\n}",
  "v.at(i)", "v.at(i) safely reads element i inside the loop."),
 ("eval", "A vector has 6 elements. What is the index of its LAST element?", "",
  "5", "Indices start at 0, so a length-6 vector has indices 0..5."),
 ("write", "Write a function  int first(const std::vector<int>& v)  that returns the first element. "
  "Use a const reference parameter.", "",
  "int first(const std::vector<int>& v) {\n    return v.at(0);\n}",
  "const reference avoids copying and signals you won't modify v; return v.at(0)."),
 ("output", "What does this print?",
  "std::vector<int> v = {5, 6, 7};\nv.pop_back();\nstd::cout << v.size() << \" \" << v.at(v.size()-1);",
  "2 6", "pop_back removes the last element (7): size becomes 2, last element is now 6."),
],
# ── Week 8: 2D vectors (matrices), strings, recursion
8: [
 ("write", "Write a single statement that creates a 3 x 3 matrix of ints "
  "(std::vector<std::vector<int>>) filled with zeros.", "",
  "std::vector<std::vector<int>> mat(3, std::vector<int>(3, 0));",
  "Outer vector of length 3, each element an inner vector(3, 0)."),
 ("write", "Write a recursive function  int factorial(int n)  (precondition: n >= 0) that returns n!.", "",
  "int factorial(int n) {\n    if (n <= 1) return 1;\n    return n * factorial(n - 1);\n}",
  "Base case n<=1 returns 1; otherwise n * factorial(n-1)."),
 ("output", "What does this print?",
  "std::vector<std::vector<int>> mat{{1, 2, 3}, {4, 5, 6}, {7, 8, 9}};\nstd::cout << mat.at(1).at(2);",
  "6", "Row 1 is {4,5,6}; column 2 of it is 6."),
 ("concept", "Why must every recursive function have a BASE CASE?", "",
  "The base case stops the recursion; without it the function would keep calling itself forever "
  "(infinite recursion) and crash (stack overflow).",
  "The recursive case must also move toward the base case."),
 ("write", "Write a recursive function  int sum_to(int n)  (precondition: n >= 0) returning "
  "0 + 1 + ... + n.", "",
  "int sum_to(int n) {\n    if (n == 0) return 0;\n    return n + sum_to(n - 1);\n}",
  "Base case n==0 -> 0; otherwise n + sum_to(n-1)."),
 ("output", "What does this recursive call print?",
  "int f(int n) { if (n == 0) return 0; return n + f(n - 1); }\nint main() { std::cout << f(4); }",
  "10", "f(4) = 4+3+2+1+0 = 10."),
 ("complete", "Fill in the row index so this reads the value 8 from the matrix.",
  "std::vector<std::vector<int>> mat{{1,2,3},{4,5,6},{7,8,9}};\nstd::cout << mat.at(______).at(1);",
  "2", "8 is in row 2 (the third row {7,8,9}), column 1."),
 ("eval", "In a 4 x 5 matrix stored as vector<vector<int>>, how many int values does it hold in total?", "",
  "20", "4 rows times 5 columns = 20 elements."),
 ("concept", "A std::string can be thought of as a vector of what?", "",
  "A vector (sequence) of chars.",
  "Each character of the string is a char, accessible by index like a vector."),
 ("write", "Write a recursive function  int power(int base, int exp)  (precondition: exp >= 0) that "
  "returns base raised to exp.", "",
  "int power(int base, int exp) {\n    if (exp == 0) return 1;\n    return base * power(base, exp - 1);\n}",
  "Base case exp==0 -> 1; otherwise base * power(base, exp-1)."),
],
# ── Week 9: structs (user-defined types), member variables, passing structs, operator overloading
9: [
 ("write", "Define a struct  Point  with two int member variables  x  and  y.", "",
  "struct Point {\n    int x;\n    int y;\n};",
  "Use the struct keyword with the two named int members (don't forget the trailing semicolon)."),
 ("write", "Given  struct Car { std::string model; unsigned int top_speed; };  create a Car for a "
  "Tesla with top speed 320 using list initialization.", "",
  "Car tesla = {\"Tesla\", 320};",
  "List-initialise the members in order: model then top_speed."),
 ("output", "What does this print?",
  "struct P { int a; int b; };\nint main() {\n    P p = {3, 4};\n    std::cout << p.a + p.b;\n}",
  "7", "p.a = 3, p.b = 4, so p.a + p.b = 7."),
 ("concept", "What does a struct let you do that a vector does not?", "",
  "A struct groups together elements of DIFFERENT types under named members; a vector holds many "
  "elements of the SAME type.",
  "e.g. a Car struct can hold a string model and an unsigned int top_speed together."),
 ("complete", "Fill in the blank to set the clown's shoe_size to 44.",
  "struct Clown { bool forgets_semicolons; unsigned int shoe_size; };\nClown c;\n______ = 44;",
  "c.shoe_size", "Access a member with the dot operator: c.shoe_size = 44;"),
 ("write", "Write a function  bool faster(const Car& a, const Car& b)  that returns true if Car a "
  "has a strictly higher top_speed than Car b. (Car has member  unsigned int top_speed.)", "",
  "bool faster(const Car& a, const Car& b) {\n    return a.top_speed > b.top_speed;\n}",
  "Take both by const reference; compare the top_speed members."),
 ("output", "What does this print?",
  "struct Box { int w; int h; };\nint area(const Box& b) { return b.w * b.h; }\nint main() {\n    Box x = {3, 5};\n    std::cout << area(x);\n}",
  "15", "area returns w*h = 3*5 = 15."),
 ("concept", "Why is it common to pass a struct to a function as a  const reference  (const T&)?", "",
  "The const reference avoids copying the whole struct (efficient) while const guarantees the "
  "function won't modify the caller's struct.",
  "Use a plain reference (T&) only when the function is meant to modify it."),
 ("write", "Define a struct  Time  with three int members  hours,  minutes,  seconds.", "",
  "struct Time {\n    int hours;\n    int minutes;\n    int seconds;\n};",
  "Three named int members inside struct Time { ... };"),
],
# ── Week 10: classes, public/private, member functions (methods), encapsulation
10: [
 ("concept", "What is the main default difference between a  struct  and a  class  in C++?", "",
  "In a struct members are public by default; in a class they are private by default (so they "
  "can't be accessed directly from outside).",
  "Otherwise structs and classes are nearly the same."),
 ("output", "What does this print?",
  "class Box {\n  public:\n    int w = 4;\n};\nint main() {\n    Box b;\n    std::cout << b.w;\n}",
  "4", "w is public, so b.w can be read; it was initialised to 4."),
 ("concept", "Why do we usually make member variables PRIVATE and provide PUBLIC member functions "
  "to change them?", "",
  "To protect the object's data (encapsulation): outside code can't put the object in an invalid "
  "state directly; it must go through controlled public methods.",
  "This keeps the class's internal rules safe."),
 ("write", "Write a class  Counter  with a private int  count  (start it at 0), a public method "
  "void increment() that adds 1, and a public method  int get() const  that returns count.", "",
  "class Counter {\n  private:\n    int count = 0;\n  public:\n    void increment() { count++; }\n    int get() const { return count; }\n};",
  "Private data, public methods to modify (increment) and read (get) it."),
 ("complete", "Add the access specifier so that  c.value  can be read from main().",
  "class C {\n    ______\n    int value = 9;\n};\nint main() { C c; std::cout << c.value; }",
  "public:", "Without public:, value is private (class default) and the access is an error."),
 ("eval", "A class has a private member variable  x. Is the statement  obj.x = 5;  in main() "
  "allowed?", "",
  "No", "x is private, so it can't be accessed directly from outside the class — that's a "
  "compile error."),
 ("output", "What does this print?",
  "class Counter {\n    int count = 0;\n  public:\n    void inc() { count++; }\n    int get() { return count; }\n};\nint main() {\n    Counter c;\n    c.inc(); c.inc(); c.inc();\n    std::cout << c.get();\n}",
  "3", "Three inc() calls raise count from 0 to 3; get() returns 3."),
 ("concept", "What is an 'object' in object-oriented terms?", "",
  "An object is an instance of a class (or struct) — a concrete value created from that type.",
  "e.g. 'Counter c;' makes c an object of class Counter."),
],
# ── Week 11: pointers, addresses, & (address-of), * (dereference)
11: [
 ("concept", "What does a POINTER store?", "",
  "A pointer stores a memory address — the location in memory of another variable.",
  "Its type says what kind of value lives at that address (e.g. int* points to an int)."),
 ("write", "Given  int num = 5;  write one statement that declares an int pointer  p  holding the "
  "address of num.", "",
  "int* p = &num;",
  "The & (address-of) operator gives num's address; store it in an int*."),
 ("output", "What does this print?",
  "int num = 5;\nint* p = &num;\nstd::cout << *p;",
  "5", "*p dereferences the pointer, reading the value at that address, which is 5."),
 ("concept", "What do the operators  &  and  *  do when working with pointers?", "",
  "& (address-of) gives the address of a variable; * (dereference) gives the value stored at the "
  "address a pointer holds.",
  "int* p = &x; reads as: p holds the address of x; *p is the value of x."),
 ("output", "What does this print?",
  "int num = 5;\nint* p = &num;\n*p = 10;\nstd::cout << num;",
  "10", "Writing through the pointer (*p = 10) changes the variable it points to, so num becomes 10."),
 ("complete", "Fill in the blank so it prints the VALUE that p points to (not the address).",
  "int x = 42;\nint* p = &x;\nstd::cout << ______;",
  "*p", "Dereference with *p to get the value (42); printing p would print the address."),
 ("concept", "What is the difference between a pointer's VALUE and the value it is DEREFERENCED to?", "",
  "The pointer's own value is an address; dereferencing it (*p) gives the data stored at that "
  "address.",
  "p -> an address; *p -> the thing living there."),
 ("eval", "If  int* p = &x;  and you want to change x through p, do you write  p = 9  or  *p = 9 ?", "",
  "*p = 9", "*p = 9 writes to the location p points at; p = 9 would (wrongly) set the pointer "
  "itself to address 9."),
],
# ── Week 12: new/delete, memory leaks, destructors, rule of three
12: [
 ("concept", "What is a MEMORY LEAK?", "",
  "Memory that was dynamically allocated (with new) but never freed (with delete); it stays "
  "reserved and unusable, wasting memory and eventually causing problems.",
  "Every new must be matched by a delete."),
 ("write", "Dynamically allocate a single int with value 7, print it, then free the memory.", "",
  "int* p = new int(7);\nstd::cout << *p;\ndelete p;",
  "new int(7) allocates and returns a pointer; print *p; delete p frees it."),
 ("concept", "State the simple rule that prevents memory leaks with new/delete.", "",
  "For every  new  there must be a matching  delete  somewhere.",
  "Allocate with new, and free exactly once with delete."),
 ("concept", "What is a DESTRUCTOR and when is it called?", "",
  "A destructor (~ClassName()) is a special member function that runs automatically when an "
  "object is deleted or goes out of scope; it cleans up the object's resources (e.g. frees "
  "memory the object allocated).",
  "Needed for classes that own dynamically allocated memory."),
 ("complete", "Add the missing line so this doesn't leak memory.",
  "int* p = new int(42);\nstd::cout << *p;\n______",
  "delete p;", "Free the allocation with delete p; (every new needs a delete)."),
 ("concept", "State the 'Rule of Three'.", "",
  "If a class needs a custom destructor, copy constructor, OR copy-assignment operator, it almost "
  "certainly needs all three — so implement all of them.",
  "It applies to classes that manage their own (dynamic) resources."),
 ("eval", "A program calls  new  four times and  delete  three times. How many allocations leak?", "",
  "1", "One allocation is never freed -> one leak."),
 ("output", "What does this print?",
  "int* p = new int(20);\n*p = *p + 5;\nstd::cout << *p;\ndelete p;",
  "25", "*p starts at 20, becomes 20+5 = 25, printed before delete."),
],
# ── Week 13: arrays (static/dynamic), indexing, pointer arithmetic
13: [
 ("write", "Declare a static int array named  a  of length 3 holding the values 10, 20, 30.", "",
  "int a[3] = {10, 20, 30};",
  "Static array: int a[3] = {10, 20, 30};"),
 ("output", "What does this print?",
  "int a[3] = {10, 20, 30};\nstd::cout << a[2];",
  "30", "Array indices start at 0, so a[2] is the third element, 30."),
 ("concept", "Name two ways a raw array differs from a std::vector.", "",
  "An array has a FIXED length and no member functions like size()/at()/push_back(); a vector can "
  "grow/shrink and offers those safe methods (a vector is 'an array on steroids').",
  "Arrays are a primitive type; vectors come from the <vector> library."),
 ("write", "Dynamically allocate an int array of length 3 with values 1, 2, 3, storing it in an "
  "int pointer  arr  (remember it must be freed later with delete[]).", "",
  "int* arr = new int[3]{1, 2, 3};",
  "new int[3]{1,2,3} allocates the array and returns a pointer to its first element."),
 ("concept", "If  p  is a pointer to an element of an int array, what does  p + 1  point to?", "",
  "The next element of the array (one int further along in memory), not the next byte.",
  "Pointer arithmetic moves in units of the pointed-to type's size."),
 ("output", "What does this print?",
  "int a[4] = {5, 6, 7, 8};\nstd::cout << a[0] << a[3];",
  "58", "a[0] = 5 and a[3] = 8, printed with no separator -> 58."),
 ("complete", "Fill in the index so this prints the last element of the array.",
  "int a[5] = {2, 4, 6, 8, 10};\nstd::cout << a[______];",
  "4", "A length-5 array's last valid index is 4."),
 ("concept", "Why must a dynamically allocated array (new int[n]) be freed with  delete[]  rather "
  "than  delete?", "",
  "delete[] frees a whole array allocation correctly; using plain delete on an array is wrong and "
  "leads to undefined behaviour / leaks.",
  "Match new[] with delete[], and new with delete."),
],
}


def write_week(week: int, items: list) -> None:
    exercises = []
    for i, (kind, q, code, ans, sol) in enumerate(items, 1):
        exercises.append({"id": f"w{week}e{i}", "kind": kind, "question": q,
                          "code": code, "answer": ans, "solution": sol})
    out = {"course": "informatik1", "week": week,
           "title": TITLES.get(week, f"Week {week}"), "exercises": exercises}
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / f"week{week}.json").write_text(json.dumps(out, indent=2))
    print(f"week {week}: {len(exercises)} exercises -> {TITLES.get(week)}")


if __name__ == "__main__":
    for w, items in sorted(WEEKS.items()):
        write_week(w, items)
