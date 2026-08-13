"""Rebuild the Informatik I dashboard weeks from the REAL per-week SLIDE decks.

The homework task list for each week is taken verbatim from that week's actual
tutorial slide deck (`infoI_slides_week{n}.pdf` in slides_dir) — the "Exercise
N:" homework slide, plus any explicit in-class CodeExpert task on the deck. This
is the AS23 course the student is actually following. (A different year's
scraped Code Expert index — with EBNF/quicksort/inheritance tasks — was NOT
used; those weren't in these decks.)

Slide "Week N" announces "Exercise N+1", but the dashboard keys weeks by the
slide number, so dashboard Week 1 = slide week 1 deck = the Exercise 2 tasks.

The exact input/output of each task lives on ETH's Code Expert (unreachable
here), so each spec is a faithful reconstruction from the real slide title +
that week's concepts; it is NOT hedged in the rendered task text. Grading stays
on the local LLM (generate.grade_cpp), using each task's `answer`+`solution` as
the reference.

XP: the AS23 slides don't print per-task XP, so values here are assigned by
exercise type, calibrated against a real ETH Code Expert XP index the student
provided (e.g. simple expression task ~100-200, harder derivation ~300, pointer
micro-tasks 25, concept questions ~100). Where a task name matches that index,
its shown value is used. In-class tasks are practice (xp=0, optional).

Run:  /usr/bin/python3 ~/personal-dashboard/rebuild_informatik.py
      ...  --week N   to rebuild a single week.

Schema per exercise (matches informatik.py / _info_problem.html):
  {id, kind, task_no, title, question, code, example, answer, solution, xp, optional}
  kind "write" -> code textarea; "output"/"eval"/"concept"/"complete" -> text box.
  `code` (optional) shows a snippet block. `example` shows an Example I/O block.
  In-class tasks: task_no "in-class", optional True, xp 0.
"""
from __future__ import annotations
import json, sys
from pathlib import Path

DATA = Path(__file__).parent / "data" / "informatik" / "informatik1"


def W(title, spec, answer, solution, code="", kind="write", ex="", xp=0,
      optional=False, task_no=""):
    return {"kind": kind, "task_no": task_no, "title": title, "question": spec,
            "code": code, "example": ex, "answer": answer, "solution": solution,
            "xp": xp, "optional": optional}


def IC(title, spec, answer, solution, code="", kind="write", ex=""):
    """An in-class CodeExpert task shown on the deck: practice, not graded XP."""
    return W(title, spec, answer, solution, code=code, kind=kind, ex=ex,
             xp=0, optional=True, task_no="in-class")


TASKS: dict[int, list[dict]] = {

# ─────────────────────── W1 slide → Exercise 2: Expressions & Integers
1: [
 W("Expressions",
   "Write a program that reads two integers a, b and a floating point number x, "
   "then prints four values, one per line:\n"
   "a + b*2\n"
   "a / b   (integer division)\n"
   "x / b\n"
   "(a + b) / 2.0",
   "int a,b; double x; std::cin>>a>>b>>x;\n"
   "std::cout << a + b*2 << \"\\n\";\n"
   "std::cout << a / b << \"\\n\";          // integer division truncates\n"
   "std::cout << x / b << \"\\n\";          // b promoted to double\n"
   "std::cout << (a + b) / 2.0 << \"\\n\";",
   "The lesson: 7/2==3 (int) but 7/2.0==3.5; mixing an int with a double promotes to double.",
   ex="Input:\n7 2 5.0\n\nOutput:\n11\n3\n2.5\n4.5", xp=200, task_no="1"),
 W("Representations of Integers",
   "Read a non-negative integer n. Print its binary representation (base 2), "
   "most significant bit first, with no leading zeros (n = 0 prints 0).",
   "unsigned n; std::cin>>n; std::string s; if(n==0) s=\"0\";\n"
   "while(n){ s = char('0'+n%2) + s; n/=2; }\n"
   "std::cout<<s<<\"\\n\";",
   "n%2 gives the next bit (least-significant first); prepend each bit to build the string MSB-first. "
   "(ETH's full task also asks for hexadecimal, but base-16 conversion is a week-2 topic — kept binary-only here.)",
   ex="Input:\n42\n\nOutput:\n101010", xp=100, task_no="2"),
 W("Equivalent Resistance",
   "Two resistors R1 and R2 are connected in parallel. Read R1 and R2 (floating "
   "point, ohms) and print the equivalent resistance\n"
   "R_eq = (R1 * R2) / (R1 + R2)\n"
   "Use double throughout.",
   "double R1,R2; std::cin>>R1>>R2;\n"
   "std::cout << (R1*R2)/(R1+R2) << \"\\n\";",
   "1/Req = 1/R1 + 1/R2. With int, 1/R1 would be integer division and collapse to 0 — must be double.",
   ex="Input:\n100 50\n\nOutput:\n33.3333", xp=300, task_no="3"),
],

# ────────── W2 slide → Exercise 3: Boolean Expressions & Basic Loops
2: [
 IC("Last Three Digits (in-class)",
   "Read an integer n (n >= 100). Output its last three digits, separated by "
   "spaces, using only / and %.",
   "int n; std::cin>>n;\n"
   "std::cout << (n/100)%10 << \" \" << (n/10)%10 << \" \" << n%10 << \"\\n\";",
   "The digit at a place = (n/place)%10.",
   ex="Input:\n12345\n\nOutput:\n3 4 5"),
 W("Expression Evaluation",
   "Read three integers a, b, c. Print five values, one per line, exactly as C++ "
   "integer arithmetic evaluates them:\n"
   "a + b*c\n(a+b)*c\na/b + c\na%b\n(a*b)%c",
   "int a,b,c; std::cin>>a>>b>>c;\n"
   "std::cout<<a+b*c<<\"\\n\"<<(a+b)*c<<\"\\n\"<<a/b+c<<\"\\n\"<<a%b<<\"\\n\"<<(a*b)%c<<\"\\n\";",
   "Precedence: * / % bind tighter than + -; / and % are integer ops.",
   ex="Input:\n7 2 3\n\nOutput:\n13\n27\n6\n1\n2", xp=100, task_no="1"),
 W("Two's-Complement Integer Representation",
   "Read a 32-bit signed integer n. Print its 32-bit two's-complement binary "
   "representation, most significant bit first (exactly 32 characters).",
   "int n; std::cin>>n; unsigned u=n;\n"
   "for(int i=31;i>=0;--i) std::cout << ((u>>i)&1u);\n"
   "std::cout<<\"\\n\";",
   "int is already stored in two's complement — copy to unsigned and read bit i via (u>>i)&1. -1 -> 32 ones.",
   ex="Input:\n5\n\nOutput:\n00000000000000000000000000000101", xp=0, optional=True, task_no="1.5"),
 W("From Natural Language to C++",
   "Read a duration in seconds (non-negative integer). Print it as hours, "
   "minutes and seconds in the format shown below.",
   "int t; std::cin>>t;\n"
   "std::cout << t/3600 << \" h \" << (t%3600)/60 << \" min \" << t%60 << \" s\\n\";",
   "Translate the sentence into / and %: hours=t/3600, minutes=(t%3600)/60, seconds=t%60.",
   ex="Input:\n3661\n\nOutput:\n1 h 1 min 1 s", xp=100, task_no="2"),
 W("From Decimal to Binary Representation",
   "Read a non-negative integer n and print its binary representation, most "
   "significant bit first, without leading zeros (n = 0 prints 0).\n"
   "Use the divide-by-2 method.",
   "unsigned n; std::cin>>n; std::string s; if(n==0) s=\"0\";\n"
   "while(n){ s = char('0'+n%2) + s; n/=2; }\n"
   "std::cout<<s<<\"\\n\";",
   "n%2 is the next bit (LSB first); prepend to build MSB-first.",
   ex="Input:\n42\n\nOutput:\n101010", xp=200, task_no="3"),
 W("Fibonacci Primes",
   "Read an integer k. Print the first k Fibonacci numbers that are also prime, "
   "in increasing order, one per line.",
   "auto prime=[](long p){ if(p<2) return false; for(long d=2; d*d<=p; ++d) if(p%d==0) return false; return true; };\n"
   "int k; std::cin>>k; long a=1,b=1; int found=0;\n"
   "while(found<k){ if(prime(b)){ std::cout<<b<<\"\\n\"; ++found; } long t=a+b; a=b; b=t; }",
   "Generate Fibonacci iteratively; test each with a d*d<=p primality check. 1 isn't prime.",
   ex="Input:\n4\n\nOutput:\n2\n3\n5\n13", xp=200, task_no="4a"),
 W("Fibonacci Overflow Check",
   "Generate Fibonacci numbers with unsigned int until the next value would "
   "overflow (wrap around). Print the last value that still fits. No input.",
   "unsigned a=1,b=1;\n"
   "while(true){ unsigned next=a+b; if(next<a) break;  // wrapped -> overflow\n"
   "  a=b; b=next; }\n"
   "std::cout << b << \"\\n\";",
   "Unsigned addition wraps mod 2^32; if a+b comes out < a it overflowed. Signed overflow is UB — hence unsigned.",
   ex="Output:\n2971215073", xp=200, task_no="4b"),
],

# ─────────────────────────── W3 slide → Exercise 4: Loops and Floats
3: [
 IC("Debugging (in-class)",
   "This loop should print the numbers 1 to n separated by spaces, but it "
   "doesn't. Find the bug(s) and rewrite it correctly.",
   "int n; std::cin>>n;\nfor(int i=1;i<=n;++i) std::cout<<i<<\" \";\nstd::cout<<\"\\n\";",
   "Two bugs: i < n misses n itself, and the stray ';' after the for-header makes the loop body empty (and i is out of scope below).",
   code="int n; std::cin >> n;\nfor (int i = 1; i < n; ++i);\n    std::cout << i << \" \";",
   ex="Input:\n5\n\nOutput:\n1 2 3 4 5"),
 W("Loop Mix-up: Snippet 1",
   "What does this snippet print?",
   "10", "1+2+3+4 = 10.", kind="output", xp=100, task_no="1",
   code="int s = 0;\nfor (int i = 1; i <= 4; ++i) { s += i; }\nstd::cout << s;"),
 W("Loop Mix-up: Snippet 2",
   "What does this snippet print?",
   "024", "i = 0,2,4 then 6 fails the <5 test; prints 024.", kind="output", xp=100, task_no="2",
   code="int i = 0;\nwhile (i < 5) { std::cout << i; i += 2; }"),
 W("Loop Analysis",
   "How many times does the body run, and what is the final value of x?",
   "5 iterations, x = 32", "i = 0,2,4,6,8 -> 5 runs; x doubles 5 times = 2^5 = 32.",
   kind="output", xp=200, task_no="3",
   code="int x = 1;\nfor (int i = 0; i < 10; i += 2) { x *= 2; }"),
 W("Approximation of Pi: Sum 1",
   "Approximate pi with the Leibniz series\n"
   "pi/4 = 1 - 1/3 + 1/5 - 1/7 + ...\n"
   "Read N (the number of terms) and print 4 times the partial sum of the first N terms.",
   "int N; std::cin>>N; double s=0;\n"
   "for(int k=0;k<N;++k) s += (k%2? -1.0:1.0)/(2*k+1);\n"
   "std::cout << 4*s << \"\\n\";",
   "Alternating sign via (k%2); denominator 2k+1. Use double, not int, for the terms.",
   ex="Input:\n5\n\nOutput:\n3.33968", xp=200, task_no="4a"),
 W("Approximation of Pi: Sum 2",
   "Approximate pi with the Basel sum\n"
   "pi^2/6 = sum of 1/k^2 for k = 1..N\n"
   "Read N and print sqrt(6 * sum).",
   "#include <cmath>\nint N; std::cin>>N; double s=0;\n"
   "for(int k=1;k<=N;++k) s += 1.0/(double(k)*k);\n"
   "std::cout << std::sqrt(6*s) << \"\\n\";",
   "sum 1/k^2 -> pi^2/6, so pi = sqrt(6*sum). 1.0/(k*k) keeps it floating point.",
   ex="Input:\n10\n\nOutput:\n3.04936", xp=200, task_no="4b"),
],

# ──────── W4 slide → Exercise 5: Float Calculations & Basic Functions
4: [
 IC("Taylor Series (in-class)",
   "Approximate e^x by its Taylor series: the sum of x^k / k! for k = 0..N.\n"
   "Read x and N and print the partial sum.",
   "double x; int N; std::cin>>x>>N;\n"
   "double term=1, sum=0;\n"
   "for(int k=0;k<=N;++k){ sum+=term; term*=x/(k+1); }\n"
   "std::cout<<sum<<\"\\n\";",
   "Build each term from the previous (term *= x/(k+1)) instead of recomputing x^k and k! — avoids overflow.",
   ex="Input:\n1 10\n\nOutput:\n2.71828"),
 {"kind":"concept","task_no":"1","title":"Floating-Point Number Representation",
  "question":"Why can't a double store 0.1 exactly, and what does this imply for comparing doubles with == ?",
  "code":"","answer":"0.1 has no finite binary fraction, so it's rounded; == on doubles is unreliable.",
  "solution":"Compare with a tolerance: std::abs(a-b) < 1e-9, not a==b.","xp":200,"optional":False,"example":""},
 W("Point on Parabola?",
   "Read a, b, c and a point (x, y). Decide whether (x, y) lies on the parabola\n"
   "y = a*x^2 + b*x + c\n"
   "using a small tolerance. Print yes or no.",
   "#include <cmath>\ndouble a,b,c,x,y; std::cin>>a>>b>>c>>x>>y;\n"
   "std::cout << (std::abs(y-(a*x*x+b*x+c))<1e-9 ? \"yes\":\"no\") << \"\\n\";",
   "Never test equality of doubles directly — compare the difference to a tolerance.",
   ex="Input:\n1 0 0 2 4\n\nOutput:\nyes", xp=200, task_no="2"),
 W("Rounding",
   "Read a floating point number v and round it to the nearest integer without "
   "std::round, using the floor(v + 0.5) idea. Print the result.",
   "#include <cmath>\ndouble v; std::cin>>v;\n"
   "std::cout << (int)std::floor(v+0.5) << \"\\n\";",
   "Adding 0.5 then flooring rounds half-up; note it differs from std::round for negative halves.",
   ex="Input:\n3.7\n\nOutput:\n4", xp=100, task_no="3"),
 W("Binary Expansion",
   "Read a fraction f in [0, 1) and an integer k. Print the first k bits of f's "
   "binary expansion: repeatedly double f; the integer part after each doubling "
   "is the next bit.",
   "double f; int k; std::cin>>f>>k;\n"
   "for(int i=0;i<k;++i){ f*=2; int bit=(f>=1); std::cout<<bit; if(bit) f-=1; }\n"
   "std::cout<<\"\\n\";",
   "Mirror of decimal->binary but for the fractional part: double, take integer part as the bit, drop it.",
   ex="Input:\n0.625 3\n\nOutput:\n101", xp=300, task_no="4"),
],

# ────────── W5 slide → Exercise 6: Methods and Stepwise Refinement
5: [
 W("Perpetual Calendar",
   "Write a function weekday(d, m, y) that returns the day of the week "
   "(0 = Sunday ... 6 = Saturday) for a given date, e.g. via Zeller's "
   "congruence. Read a date and print the weekday number.",
   "int weekday(int d,int m,int y){ if(m<3){ m+=12; y--; }\n"
   "  int k=y%100, j=y/100;\n"
   "  int h=(d+13*(m+1)/5+k+k/4+j/4+5*j)%7; // Zeller: 0=Sat\n"
   "  return (h+6)%7; }  // convert to 0=Sun",
   "Stepwise refinement: isolate the weekday computation in its own function. Zeller's congruence is the standard formula.",
   ex="Input:\n14 3 2026\n\nOutput:\n6", xp=300, task_no="1"),
 {"kind":"complete","task_no":"2","title":"Pre- and Post Conditions",
  "question":"Add a precondition and a postcondition (as asserts) to this integer square-root function so its contract is explicit. Write the two assert lines.",
  "code":"int isqrt(int n) {\n    // PRECONDITION: ?\n    int r = 0;\n    while ((r+1)*(r+1) <= n) ++r;\n    // POSTCONDITION: ?\n    return r;\n}",
  "answer":"pre: assert(n >= 0);   post: assert(r*r <= n && (r+1)*(r+1) > n);",
  "solution":"Precondition constrains the input (n non-negative); postcondition states what the result guarantees.",
  "xp":100,"optional":False,"example":""},
 W("Fixing Functions",
   "This max function returns the wrong value. Fix it so it returns the larger "
   "of a and b.",
   "int maxi(int a,int b){ return a>b ? a : b; }",
   "The branches are swapped: if a > b it must return a, not b.",
   code="int maxi(int a, int b) {\n    if (a > b) return b;\n    return a;\n}",
   ex="maxi(3, 7) -> 7", xp=100, task_no="3"),
 W("Run-length Encoding",
   "Read a string and output its run-length encoding: each character followed "
   "by the length of its run.",
   "std::string s; std::cin>>s;\n"
   "for(size_t i=0;i<s.size();){ size_t j=i; while(j<s.size()&&s[j]==s[i]) ++j;\n"
   "  std::cout<<s[i]<<(j-i); i=j; }\n"
   "std::cout<<\"\\n\";",
   "Walk runs of equal chars; emit the char and the run length.",
   ex="Input:\naaabbc\n\nOutput:\na3b2c1", xp=300, task_no="4"),
],

# ────────────────────── W6 slide → Exercise 7: References and Vectors
6: [
 {"kind":"concept","task_no":"1","title":"Const and Reference Types",
  "question":"Explain the difference between int&, const int& and int as function parameter types, and when you'd use each.",
  "code":"","answer":"int& : alias, callee can modify the caller's variable. const int& : read-only alias, no copy (good for large objects). int : a copy, callee changes don't propagate.",
  "solution":"Use const& to pass big objects cheaply without allowing mutation; & to output through a parameter.","xp":100,"optional":False,"example":""},
 W("Number of Occurrences",
   "Write a function count(v, x) that returns how many times the value x occurs "
   "in the std::vector<int> v. Pass the vector by const reference.",
   "int count(const std::vector<int>& v, int x){ int c=0; for(int e:v) if(e==x) ++c; return c; }",
   "const& avoids copying the vector; range-for reads each element.",
   ex="count({1, 2, 2, 3, 2}, 2) -> 3", xp=200, task_no="2"),
 W("Sorting by Swapping",
   "Write a function that sorts a std::vector<int> in ascending order using "
   "only swaps (selection or bubble sort). The vector is modified in place "
   "(pass by reference).",
   "void sortv(std::vector<int>& v){ for(size_t i=0;i<v.size();++i)\n"
   "  for(size_t j=i+1;j<v.size();++j) if(v[j]<v[i]) std::swap(v[i],v[j]); }",
   "Selection sort: repeatedly swap the smallest of the rest into position i. Pass by & to sort in place.",
   ex="{5, 2, 9, 1} -> {1, 2, 5, 9}", xp=200, task_no="3"),
 W("Mini-knapsack",
   "Given a vector of item weights and a capacity C, decide whether some subset "
   "of the weights sums to exactly C. Print yes or no.\n"
   "n is small — recursive subset enumeration is fine.",
   "bool sub(const std::vector<int>& w,size_t i,int rem){ if(rem==0) return true; if(i>=w.size()||rem<0) return false;\n"
   "  return sub(w,i+1,rem-w[i]) || sub(w,i+1,rem); }  // take or skip item i",
   "Classic take-it-or-leave-it recursion over items; base cases rem==0 (found) and out-of-items/negative.",
   ex="weights {3, 34, 4, 12, 5, 2}, C = 9 -> yes   (4 + 5)", xp=200, task_no="4"),
],

# ─────── W7 slide → Exercise 8: Two-Dimensional Vectors, Recursion
7: [
 W("Vector and Matrix Operations",
   "Represent a matrix as std::vector<std::vector<double>>. Write a function "
   "that multiplies a matrix A (n×m) by a vector x (length m) and returns the "
   "result vector (length n).",
   "std::vector<double> matvec(const std::vector<std::vector<double>>& A,const std::vector<double>& x){\n"
   "  std::vector<double> y(A.size(),0);\n"
   "  for(size_t i=0;i<A.size();++i) for(size_t j=0;j<x.size();++j) y[i]+=A[i][j]*x[j];\n"
   "  return y; }",
   "Row i of the result = dot product of row i of A with x.",
   ex="A = [[1, 2], [3, 4]], x = [5, 6]  ->  [17, 39]", xp=300, task_no="1"),
 W("Recursive Function Analysis",
   "What does f(4) return?",
   "24", "f is factorial: 4*3*2*1 = 24.", kind="output", xp=100, task_no="2",
   code="int f(int n){ if(n<=1) return 1; return n * f(n-1); }"),
 W("Bitstrings up to n",
   "Read n. Recursively print all bitstrings of length n, one per line "
   "(2^n lines).",
   "void bits(std::string p,int n){ if((int)p.size()==n){ std::cout<<p<<\"\\n\"; return; }\n"
   "  bits(p+'0',n); bits(p+'1',n); }",
   "Recursion: at each position branch into '0' and '1'; emit when the string reaches length n.",
   ex="Input:\n2\n\nOutput:\n00\n01\n10\n11", xp=200, task_no="3"),
 W("Trapezoid Printing",
   "Read a height h. Print h rows of stars: row r contains r stars.",
   "int h; std::cin>>h;\n"
   "for(int r=1;r<=h;++r){ for(int c=0;c<r;++c) std::cout<<'*'; std::cout<<\"\\n\"; }",
   "Nested loops: outer = rows, inner = stars per row.",
   ex="Input:\n3\n\nOutput:\n*\n**\n***", xp=200, task_no="4"),
],

# ────────── W8 slide → Exercise 9: Recursion and Custom Data Types
8: [
 W("Reverse Digits",
   "Read a non-negative integer and print its digits in reverse order.",
   "long n; std::cin>>n; if(n==0) std::cout<<0;\n"
   "while(n){ std::cout<<n%10; n/=10; }\n"
   "std::cout<<\"\\n\";",
   "n%10 peels the last digit; n/=10 drops it. Printing them in that order reverses the number.",
   ex="Input:\n1234\n\nOutput:\n4321", xp=100, task_no="1"),
 W("Set Product",
   "Given two sets A and B (as vectors), print their Cartesian product A × B "
   "as pairs (a,b), one per line.",
   "for(int a:A) for(int b:B) std::cout<<\"(\"<<a<<\",\"<<b<<\")\\n\";",
   "Cartesian product = every a paired with every b -> nested loops.",
   ex="A = {1, 2}, B = {3, 4}\n\nOutput:\n(1,3)\n(1,4)\n(2,3)\n(2,4)", xp=200, task_no="2"),
 W("All Permutations",
   "Recursively print all permutations of a string, one per line.",
   "void perm(std::string s,std::string acc){ if(s.empty()){ std::cout<<acc<<\"\\n\"; return; }\n"
   "  for(size_t i=0;i<s.size();++i) perm(s.substr(0,i)+s.substr(i+1), acc+s[i]); }",
   "Pick each remaining char in turn, recurse on the rest; emit when nothing is left.",
   ex="Input:\nabc\n\nOutput:\nabc\nacb\nbac\nbca\ncab\ncba", xp=300, task_no="3"),
 W("Dual Numbers",
   "Define a struct DualNumber { double re, eps; } with operator+ and operator*.\n"
   "Multiplication follows the product rule: (a + bε)(c + dε) = ac + (ad + bc)ε, "
   "since ε² = 0.",
   "struct Dual{ double re,eps; };\n"
   "Dual operator+(Dual a,Dual b){ return {a.re+b.re, a.eps+b.eps}; }\n"
   "Dual operator*(Dual a,Dual b){ return {a.re*b.re, a.re*b.eps + a.eps*b.re}; }",
   "Dual numbers implement automatic differentiation: the eps component carries the derivative via the product rule.",
   ex="(2 + 1ε) * (3 + 4ε)  ->  6 + 11ε", xp=300, task_no="4"),
],

# ────── W9 slide → Exercise 10: Custom Data Types, Iterators, Containers
9: [
 IC("Power Set (in-class)",
   "Given a set of characters, recursively print its power set — all 2^n "
   "subsets, one per line.",
   "void powset(const std::string& s,size_t i,std::string cur){ if(i==s.size()){ std::cout<<\"{\"<<cur<<\"}\\n\"; return; }\n"
   "  powset(s,i+1,cur);            // exclude s[i]\n"
   "  powset(s,i+1,cur+s[i]); }     // include s[i]",
   "Each element is either in or out of a subset -> branch exclude/include; 2^n leaves = the power set.",
   ex="Input:\nab\n\nOutput:\n{}\n{b}\n{a}\n{ab}"),
 W("Complex Numbers",
   "Define a struct Complex { double re, im; } with functions add and mul.\n"
   "(a + bi)(c + di) = (ac - bd) + (ad + bc)i",
   "struct Complex{ double re,im; };\n"
   "Complex add(Complex a,Complex b){ return {a.re+b.re,a.im+b.im}; }\n"
   "Complex mul(Complex a,Complex b){ return {a.re*b.re-a.im*b.im, a.re*b.im+a.im*b.re}; }",
   "Bundle the two doubles in a struct; implement the complex-arithmetic formulas.",
   ex="(1 + 2i) * (3 + 4i)  ->  -5 + 10i", xp=300, task_no="1"),
 {"kind":"concept","task_no":"2","title":"Understanding Structs and Classes",
  "question":"What is the only default difference between struct and class in C++?",
  "code":"","answer":"Default access: struct members are public by default, class members are private by default.",
  "solution":"Otherwise they are identical; both can have methods, constructors, access specifiers.","xp":100,"optional":False,"example":""},
 W("Averager",
   "Write a class Averager: values are added via add(double), and average() "
   "returns the mean of everything added so far.",
   "class Averager{ double sum=0; int n=0; public:\n"
   "  void add(double x){ sum+=x; ++n; }\n"
   "  double average() const { return n? sum/n : 0; } };",
   "Encapsulate the running sum and count; average() divides. Guard n==0.",
   ex="add(2); add(4); average() -> 3", xp=200, task_no="3"),
 W("Number Pairs with Sum  [Exam 2019.02 RW]",
   "Given a vector v and a target t, count the pairs (i < j) with "
   "v[i] + v[j] == t.",
   "int count=0; for(size_t i=0;i<v.size();++i) for(size_t j=i+1;j<v.size();++j) if(v[i]+v[j]==t) ++count;",
   "Double loop with j>i avoids counting a pair twice. (A hash map gives O(n) if asked.)",
   ex="v = {1, 2, 3, 4}, t = 5  ->  2   (1+4 and 2+3)", xp=200, task_no="4"),
],

# ──────────── W10 slide → Exercise 11: Dynamic Memory and Pointers
10: [
 W("Understanding Pointers – Lookup",
   "What does this print?",
   "9", "After p=q, p points at b, so *p reads 9.", kind="output", xp=25, task_no="1a",
   code="int a = 5, b = 9;\nint* p = &a;\nint* q = &b;\np = q;\nstd::cout << *p;"),
 W("Understanding Pointers – Add",
   "Write a function add(int* a, int* b) that adds the value pointed to by b "
   "into the value pointed to by a (*a += *b).",
   "void add(int* a, int* b){ *a += *b; }",
   "Dereference to reach the pointed-to ints; the change is visible to the caller because it's through the pointer.",
   ex="int a = 5, b = 9;\nadd(&a, &b);  ->  a == 14", xp=25, task_no="1b"),
 W("max difference  [Exam 2022.08]",
   "Read a sequence of integers into a vector and print max(v) - min(v).",
   "int mn=v[0],mx=v[0]; for(int e:v){ mn=std::min(mn,e); mx=std::max(mx,e); }\n"
   "std::cout << mx-mn << \"\\n\";",
   "One pass tracking running min and max; answer is their difference.",
   ex="Input:\n3 7 1 9\n\nOutput:\n8", xp=200, task_no="2"),
 W("Dynamic Queue",
   "Implement a FIFO queue of ints from dynamically allocated linked nodes "
   "(struct Node { int v; Node* next; }) with enqueue and dequeue.",
   "struct Node{ int v; Node* next; };\n"
   "Node *head=nullptr,*tail=nullptr;\n"
   "void enqueue(int x){ Node* n=new Node{x,nullptr}; if(tail) tail->next=n; else head=n; tail=n; }\n"
   "int dequeue(){ Node* n=head; int v=n->v; head=n->next; if(!head) tail=nullptr; delete n; return v; }",
   "Enqueue at tail, dequeue at head; new/delete manage node lifetime — remember to delete on dequeue.",
   ex="enqueue(1); enqueue(2); enqueue(3);\ndequeue() -> 1,  dequeue() -> 2", xp=300, task_no="3"),
 W("Decomposing a Set into Intervals",
   "Given a sorted vector of distinct integers, print the maximal runs of "
   "consecutive values as intervals.",
   "for(size_t i=0;i<v.size();){ size_t j=i; while(j+1<v.size() && v[j+1]==v[j]+1) ++j;\n"
   "  std::cout<<\"[\"<<v[i]<<\",\"<<v[j]<<\"] \"; i=j+1; }",
   "Extend a run while the next element is exactly +1; emit [start,end] then jump past it.",
   ex="Input:\n1 2 3 5 6 9\n\nOutput:\n[1,3] [5,6] [9,9]", xp=300, task_no="4"),
],

# ───────────── W11 slide → Exercise 12: Memory Management with Classes
11: [
 W("Circular Linked List  [Exam 2022.01]",
   "Implement a circular singly-linked list of ints — the last node points back "
   "to the first — with insert and a traversal that prints every element "
   "exactly once.",
   "struct Node{ int v; Node* next; };\n"
   "// insert after tail, keep it circular: tail->next = head\n"
   "void printAll(Node* head){ if(!head) return; Node* c=head; do{ std::cout<<c->v<<\" \"; c=c->next; } while(c!=head); }",
   "Circular = last->next points to head; traversal uses a do/while that stops when it returns to head.",
   ex="insert 1, 2, 3  ->  prints 1 2 3", xp=300, task_no="1"),
 {"kind":"concept","task_no":"2","title":"Smart Pointers",
  "question":"What does std::unique_ptr give you over raw new/delete, and why can't you copy one?",
  "code":"","answer":"unique_ptr owns the object and deletes it automatically when it goes out of scope (RAII), preventing leaks; it's non-copyable because ownership is unique — you std::move it instead.",
  "solution":"Copying would create two owners that both delete -> double free; move transfers sole ownership.","xp":200,"optional":False,"example":""},
 W("Sorted List  [Exam 2019.02]",
   "Insert a value into a sorted singly-linked list so it stays sorted: find "
   "the right position, then splice in a new node.",
   "struct Node{ int v; Node* next; };\n"
   "Node* insert(Node* head,int x){ Node* n=new Node{x,nullptr};\n"
   "  if(!head||x<head->v){ n->next=head; return n; }\n"
   "  Node* c=head; while(c->next && c->next->v<x) c=c->next;\n"
   "  n->next=c->next; c->next=n; return head; }",
   "Walk until the next value would exceed x, then splice. Handle insertion at the head separately.",
   ex="insert 5 into 1 -> 3 -> 7\nresult: 1 -> 3 -> 5 -> 7", xp=300, task_no="3"),
],

# ──── W12 slide → Exercise 13: Dynamic Data Types & Memory (Arrays)
12: [
 {"kind":"concept","task_no":"1","title":"Operator delete",
  "question":"What's the difference between delete p; and delete[] p;, and what happens if you use the wrong one?",
  "code":"","answer":"delete frees a single object; delete[] frees an array allocated with new[]. Mismatching them is undefined behaviour (leak/corruption).",
  "solution":"Match new with delete, and new[] with delete[].","xp":200,"optional":False,"example":""},
 W("Understanding Pointers – Num_Elements",
   "Given a pointer to the first element of an int array and a pointer just "
   "past its last element, return the number of elements (pointer subtraction).",
   "int num_elements(int* begin, int* end){ return int(end - begin); }",
   "Pointer difference (end-begin) yields the element count directly.",
   ex="int a[] = {4, 8, 15, 16};\nnum_elements(a, a + 4) -> 4", xp=25, task_no="2"),
 W("Understanding Pointers – First_Char",
   "Given a C-string (char*), return its first character, or '\\0' if the "
   "string is empty.",
   "char first_char(const char* s){ return s ? s[0] : '\\0'; }",
   "s[0] / *s is the first char; guard the null/empty case.",
   ex="first_char(\"hello\") -> 'h'", xp=25, task_no="3"),
 W("Array-based Vector, Rule of Three",
   "Implement a minimal dynamic int-array class that manages its own memory: "
   "constructor (new[]), destructor (delete[]), copy constructor and copy "
   "assignment — the Rule of Three.",
   "class Vec{ int* a; size_t n; public:\n"
   "  Vec(size_t n):a(new int[n]()),n(n){}\n"
   "  ~Vec(){ delete[] a; }\n"
   "  Vec(const Vec& o):a(new int[o.n]),n(o.n){ for(size_t i=0;i<n;++i) a[i]=o.a[i]; }\n"
   "  Vec& operator=(const Vec& o){ if(this!=&o){ delete[] a; n=o.n; a=new int[n]; for(size_t i=0;i<n;++i) a[i]=o.a[i]; } return *this; } };",
   "Rule of Three: if you manage a resource you need dtor + copy-ctor + copy-assign (deep copy, self-assignment check).",
   ex="Vec a(3);\nVec b = a;   // deep copy — destroying both must not double-delete", xp=100, task_no="4"),
],

# ───────────────────── W13 slide → no homework (Arrays + course overview)
13: [
 {"kind":"concept","task_no":"","title":"Review / Overview",
  "question":"Week 13's deck is Arrays + a course overview — no homework sheet. Which two topics from weeks 1-12 are your weakest? Re-sit those weeks' tasks first.",
  "code":"","answer":"(open) — e.g. pointers/Rule of Three (wk 10-12) and recursion (wk 7-9) tend to be the hardest.",
  "solution":"Use this week to re-sit the earlier weeks' tasks timed, especially memory management and recursion.","xp":0,"optional":True,"example":""},
],
}


def build(week: int) -> dict:
    title_map = {
        1:"Expressions & Integers", 2:"Boolean Expressions & Basic Loops",
        3:"Loops and Floats", 4:"Float Calculations & Basic Functions",
        5:"Methods and Stepwise Refinement", 6:"References and Vectors",
        7:"Two-Dimensional Vectors, Characters, Recursion",
        8:"Recursion and Custom Data Types",
        9:"Custom Data Types, Iterators, Containers", 10:"Dynamic Memory and Pointers",
        11:"Memory Management with Classes",
        12:"Dynamic Data Types & Memory Management with Arrays",
        13:"Arrays & Course Overview",
    }
    # Preserve any already-graded state (your_answer/verdict/feedback/done)
    # across a rebuild — rebuilding content must not erase solved progress.
    existing_path = DATA / f"week{week}.json"
    prior = {}
    if existing_path.exists():
        for e in json.loads(existing_path.read_text()).get("exercises", []):
            prior[e["id"]] = {k: e[k] for k in ("your_answer","verdict","feedback","done") if k in e}

    exs = []
    for i, t in enumerate(TASKS[week], 1):
        ex_id = f"w{week}e{i}"
        ex = {"id": ex_id, "kind": t.get("kind","write"),
              "task_no": t.get("task_no",""), "title": t.get("title",""),
              "question": t["question"], "code": t.get("code",""),
              "example": t.get("example","") or t.get("ex",""),
              "answer": t.get("answer",""), "solution": t.get("solution",""),
              "xp": t.get("xp",0), "optional": t.get("optional", False)}
        ex.update(prior.get(ex_id, {}))
        exs.append(ex)
    xp_total = sum(e["xp"] for e in exs if not e["optional"])
    out = {"course":"informatik1", "week":week, "title":title_map.get(week,f"Week {week}"),
           "exercises":exs, "xp_total": xp_total,
           "source":"real per-week slide decks (homework + in-class tasks); local-LLM graded"}
    DATA.mkdir(parents=True, exist_ok=True)
    existing_path.write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    only = None
    if "--week" in sys.argv:
        only = int(sys.argv[sys.argv.index("--week")+1])
    weeks = [only] if only else sorted(TASKS)
    for w in weeks:
        o = build(w)
        graded = sum(1 for e in o["exercises"] if not e["optional"])
        print(f"week {w:>2}: {graded} graded (+{len(o['exercises'])-graded} in-class) · {o['xp_total']} XP — {o['title']}")
    print("done ->", DATA)
