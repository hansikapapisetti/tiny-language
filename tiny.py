# tiny.py - my own programming language, "Tiny"
#
# It works in 3 steps, same as real languages like Python:
#   1. TOKENIZER  - chops the code text into pieces ("let", "x", "=", "5")
#   2. PARSER     - turns the pieces into a tree that shows the structure
#   3. INTERPRETER - walks the tree and actually runs it
#
# Run a file:     python tiny.py examples.tiny
# Interactive:    python tiny.py

import sys

sys.setrecursionlimit(20000)

KEYWORDS = ["let", "func", "return", "if", "else", "while",
            "true", "false", "nil", "and", "or", "not"]


class TinyError(Exception):
    pass


# =====================================================================
# STEP 1: TOKENIZER
# each token is (kind, value, line number)
# =====================================================================

def tokenize(code):
    tokens = []
    i = 0
    line = 1
    while i < len(code):
        c = code[i]
        if c == "\n":
            line += 1
            i += 1
        elif c in " \t\r":
            i += 1
        elif c == "#":  # comment, skip to end of line
            while i < len(code) and code[i] != "\n":
                i += 1
        elif c.isdigit():
            start = i
            while i < len(code) and (code[i].isdigit() or code[i] == "."):
                i += 1
            text = code[start:i]
            if "." in text:
                tokens.append(("num", float(text), line))
            else:
                tokens.append(("num", int(text), line))
        elif c.isalpha() or c == "_":
            start = i
            while i < len(code) and (code[i].isalnum() or code[i] == "_"):
                i += 1
            word = code[start:i]
            if word in KEYWORDS:
                tokens.append(("kw", word, line))
            else:
                tokens.append(("name", word, line))
        elif c == '"':
            i += 1
            start = i
            while i < len(code) and code[i] != '"':
                i += 1
            if i >= len(code):
                raise TinyError("line " + str(line) + ": you forgot to close a string")
            tokens.append(("str", code[start:i], line))
            i += 1
        else:
            two = code[i:i + 2]
            if two in ["==", "!=", "<=", ">="]:
                tokens.append(("op", two, line))
                i += 2
            elif c in "+-*/%<>=(){}[],;":
                tokens.append(("op", c, line))
                i += 1
            else:
                raise TinyError("line " + str(line) + ": I don't know what '" + c + "' means")
    tokens.append(("eof", None, line))
    return tokens


# =====================================================================
# STEP 2: PARSER
# turns tokens into a tree made of tuples, like ("bin", "+", left, right, line)
# each function handles one level of "order of operations"
# =====================================================================

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos]

    def advance(self):
        t = self.tokens[self.pos]
        self.pos += 1
        return t

    def check(self, value):
        t = self.peek()
        return t[0] in ("op", "kw") and t[1] == value

    def expect(self, value):
        t = self.advance()
        if t[0] not in ("op", "kw") or t[1] != value:
            got = "end of file" if t[0] == "eof" else "'" + str(t[1]) + "'"
            raise TinyError("line " + str(t[2]) + ": expected '" + value + "' but got " + got)
        return t

    def expect_name(self):
        t = self.advance()
        if t[0] != "name":
            raise TinyError("line " + str(t[2]) + ": expected a name but got '" + str(t[1]) + "'")
        return t[1]

    # ----- statements -----

    def program(self):
        statements = []
        while self.peek()[0] != "eof":
            statements.append(self.statement())
        return statements

    def block(self):
        self.expect("{")
        statements = []
        while not self.check("}"):
            if self.peek()[0] == "eof":
                raise TinyError("you're missing a '}' somewhere")
            statements.append(self.statement())
        self.expect("}")
        return statements

    def params(self):
        self.expect("(")
        names = []
        if not self.check(")"):
            names.append(self.expect_name())
            while self.check(","):
                self.advance()
                names.append(self.expect_name())
        self.expect(")")
        return names

    def statement(self):
        line = self.peek()[2]

        if self.check(";"):
            self.advance()
            return ("pass", line)

        if self.check("let"):
            self.advance()
            name = self.expect_name()
            self.expect("=")
            return ("let", line, name, self.expression())

        # "func name(...)" is a declaration, "func(...)" is an expression
        if self.check("func") and self.tokens[self.pos + 1][0] == "name":
            self.advance()
            name = self.expect_name()
            params = self.params()
            body = self.block()
            return ("let", line, name, ("func", name, params, body))

        if self.check("return"):
            self.advance()
            if self.check("}"):
                return ("return", line, ("nil",))
            return ("return", line, self.expression())

        if self.check("if"):
            self.advance()
            condition = self.expression()
            body = self.block()
            else_body = []
            if self.check("else"):
                self.advance()
                if self.check("if"):
                    else_body = [self.statement()]  # else if
                else:
                    else_body = self.block()
            return ("if", line, condition, body, else_body)

        if self.check("while"):
            self.advance()
            condition = self.expression()
            body = self.block()
            return ("while", line, condition, body)

        expr = self.expression()
        if self.check("="):
            self.advance()
            value = self.expression()
            if expr[0] == "var":
                return ("assign", line, expr[1], value)
            if expr[0] == "index":
                return ("setindex", line, expr[1], expr[2], value)
            raise TinyError("line " + str(line) + ": you can't assign to that")
        return ("expr", line, expr)

    # ----- expressions (lowest priority first) -----

    def expression(self):
        return self.or_expr()

    def or_expr(self):
        left = self.and_expr()
        while self.check("or"):
            self.advance()
            left = ("or", left, self.and_expr())
        return left

    def and_expr(self):
        left = self.comparison()
        while self.check("and"):
            self.advance()
            left = ("and", left, self.comparison())
        return left

    def comparison(self):
        left = self.add_sub()
        while self.peek()[1] in ["==", "!=", "<", ">", "<=", ">="] and self.peek()[0] == "op":
            op, line = self.advance()[1:]
            left = ("bin", op, left, self.add_sub(), line)
        return left

    def add_sub(self):
        left = self.mul_div()
        while self.check("+") or self.check("-"):
            op, line = self.advance()[1:]
            left = ("bin", op, left, self.mul_div(), line)
        return left

    def mul_div(self):
        left = self.unary()
        while self.check("*") or self.check("/") or self.check("%"):
            op, line = self.advance()[1:]
            left = ("bin", op, left, self.unary(), line)
        return left

    def unary(self):
        if self.check("-"):
            line = self.advance()[2]
            return ("neg", self.unary(), line)
        if self.check("not"):
            self.advance()
            return ("not", self.unary())
        return self.call_or_index()

    def call_or_index(self):
        expr = self.primary()
        while True:
            if self.check("("):
                line = self.advance()[2]
                args = []
                if not self.check(")"):
                    args.append(self.expression())
                    while self.check(","):
                        self.advance()
                        args.append(self.expression())
                self.expect(")")
                expr = ("call", expr, args, line)
            elif self.check("["):
                line = self.advance()[2]
                index = self.expression()
                self.expect("]")
                expr = ("index", expr, index, line)
            else:
                return expr

    def primary(self):
        t = self.advance()
        kind, value, line = t
        if kind == "num":
            return ("num", value)
        if kind == "str":
            return ("str", value)
        if kind == "name":
            return ("var", value, line)
        if kind == "kw" and value == "true":
            return ("bool", True)
        if kind == "kw" and value == "false":
            return ("bool", False)
        if kind == "kw" and value == "nil":
            return ("nil",)
        if kind == "kw" and value == "func":  # anonymous function
            params = self.params()
            body = self.block()
            return ("func", "anonymous", params, body)
        if kind == "op" and value == "(":
            expr = self.expression()
            self.expect(")")
            return expr
        if kind == "op" and value == "[":
            items = []
            if not self.check("]"):
                items.append(self.expression())
                while self.check(","):
                    self.advance()
                    items.append(self.expression())
            self.expect("]")
            return ("list", items)
        got = "end of file" if kind == "eof" else "'" + str(value) + "'"
        raise TinyError("line " + str(line) + ": didn't expect " + got + " here")


# =====================================================================
# STEP 3: INTERPRETER
# =====================================================================

class Environment:
    # holds variables. each function call gets its own Environment whose
    # "parent" is where the function was created. that's how closures work.
    def __init__(self, parent=None):
        self.vars = {}
        self.parent = parent

    def define(self, name, value):
        self.vars[name] = value

    def get(self, name, line):
        env = self
        while env is not None:
            if name in env.vars:
                return env.vars[name]
            env = env.parent
        raise TinyError("line " + str(line) + ": '" + name + "' doesn't exist")

    def set(self, name, value, line):
        env = self
        while env is not None:
            if name in env.vars:
                env.vars[name] = value
                return
            env = env.parent
        raise TinyError("line " + str(line) + ": '" + name + "' doesn't exist (use 'let' first)")


class Function:
    def __init__(self, name, params, body, closure):
        self.name = name
        self.params = params
        self.body = body
        self.closure = closure


class ReturnValue(Exception):
    # used to jump out of a function when we hit "return"
    def __init__(self, value):
        self.value = value


def is_true(value):
    if value is None or value is False:
        return False
    return True


def to_text(value):
    if value is None:
        return "nil"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, list):
        return "[" + ", ".join(to_text(v) for v in value) + "]"
    if isinstance(value, Function):
        return "<func " + value.name + ">"
    if callable(value):
        return "<built-in func>"
    return str(value)


def do_math(op, a, b, line):
    try:
        if op == "+":
            if isinstance(a, str) or isinstance(b, str):
                return to_text(a) + to_text(b)
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            if b == 0:
                raise TinyError("line " + str(line) + ": can't divide by zero")
            result = a / b
            if isinstance(a, int) and isinstance(b, int) and result == int(result):
                return int(result)
            return result
        if op == "%":
            return a % b
        if op == "==":
            return a == b
        if op == "!=":
            return a != b
        if op == "<":
            return a < b
        if op == ">":
            return a > b
        if op == "<=":
            return a <= b
        if op == ">=":
            return a >= b
    except TypeError:
        raise TinyError("line " + str(line) + ": can't do " + to_text(a) + " " + op + " " + to_text(b))


def evaluate(node, env):
    kind = node[0]
    if kind in ("num", "str", "bool"):
        return node[1]
    if kind == "nil":
        return None
    if kind == "var":
        return env.get(node[1], node[2])
    if kind == "list":
        return [evaluate(item, env) for item in node[1]]
    if kind == "func":
        return Function(node[1], node[2], node[3], env)
    if kind == "neg":
        value = evaluate(node[1], env)
        if not isinstance(value, (int, float)):
            raise TinyError("line " + str(node[2]) + ": can't make " + to_text(value) + " negative")
        return -value
    if kind == "not":
        return not is_true(evaluate(node[1], env))
    if kind == "and":
        left = evaluate(node[1], env)
        return evaluate(node[2], env) if is_true(left) else left
    if kind == "or":
        left = evaluate(node[1], env)
        return left if is_true(left) else evaluate(node[2], env)
    if kind == "bin":
        return do_math(node[1], evaluate(node[2], env), evaluate(node[3], env), node[4])
    if kind == "index":
        thing = evaluate(node[1], env)
        index = evaluate(node[2], env)
        if not isinstance(thing, (list, str)):
            raise TinyError("line " + str(node[3]) + ": can only use [] on lists and strings")
        if not isinstance(index, int) or index < 0 or index >= len(thing):
            raise TinyError("line " + str(node[3]) + ": index " + to_text(index) + " is out of range")
        return thing[index]
    if kind == "call":
        func = evaluate(node[1], env)
        args = [evaluate(a, env) for a in node[2]]
        return call_function(func, args, node[3])
    raise TinyError("unknown expression " + kind)


def call_function(func, args, line):
    if isinstance(func, Function):
        if len(args) != len(func.params):
            raise TinyError("line " + str(line) + ": " + func.name + " wants " +
                            str(len(func.params)) + " arguments but got " + str(len(args)))
        local = Environment(func.closure)
        for i in range(len(args)):
            local.define(func.params[i], args[i])
        try:
            run_block(func.body, local)
        except ReturnValue as r:
            return r.value
        return None
    if callable(func):  # built-in function written in python
        try:
            return func(*args)
        except TypeError:
            raise TinyError("line " + str(line) + ": wrong arguments for built-in function")
    raise TinyError("line " + str(line) + ": " + to_text(func) + " is not a function")


def run_block(statements, env):
    for s in statements:
        execute(s, env)


def execute(node, env):
    kind = node[0]
    line = node[1]
    if kind == "pass":
        return
    if kind == "let":
        env.define(node[2], evaluate(node[3], env))
    elif kind == "assign":
        env.set(node[2], evaluate(node[3], env), line)
    elif kind == "setindex":
        thing = evaluate(node[2], env)
        index = evaluate(node[3], env)
        if not isinstance(thing, list):
            raise TinyError("line " + str(line) + ": can only change items in a list")
        if not isinstance(index, int) or index < 0 or index >= len(thing):
            raise TinyError("line " + str(line) + ": index " + to_text(index) + " is out of range")
        thing[index] = evaluate(node[4], env)
    elif kind == "expr":
        evaluate(node[2], env)
    elif kind == "return":
        raise ReturnValue(evaluate(node[2], env))
    elif kind == "if":
        if is_true(evaluate(node[2], env)):
            run_block(node[3], Environment(env))
        else:
            run_block(node[4], Environment(env))
    elif kind == "while":
        while is_true(evaluate(node[2], env)):
            run_block(node[3], Environment(env))


# ----- built-in functions -----

def builtin_print(*args):
    print(" ".join(to_text(a) for a in args))


def builtin_push(lst, item):
    lst.append(item)
    return lst


def builtin_input(prompt=""):
    text = input(prompt)
    try:
        return int(text)
    except ValueError:
        return text


def make_global_env():
    env = Environment()
    env.define("print", builtin_print)
    env.define("len", lambda x: len(x))
    env.define("push", builtin_push)
    env.define("pop", lambda lst: lst.pop())
    env.define("str", to_text)
    env.define("input", builtin_input)
    env.define("floor", lambda x: int(x // 1))
    return env


def run(code, env):
    tokens = tokenize(code)
    tree = Parser(tokens).program()
    try:
        run_block(tree, env)
    except ReturnValue:
        raise TinyError("'return' used outside of a function")
    except RecursionError:
        raise TinyError("too much recursion (infinite loop?)")


def repl():
    print("Tiny language. type 'exit' to quit.")
    env = make_global_env()
    while True:
        try:
            code = input("tiny> ")
        except EOFError:
            break
        if code.strip() == "exit":
            break
        # keep reading lines if the user opened a { and hasn't closed it
        while code.count("{") > code.count("}"):
            code += "\n" + input("...   ")
        try:
            tree = Parser(tokenize(code)).program()
            # if it's just an expression, show the answer like python does
            if len(tree) == 1 and tree[0][0] == "expr":
                result = evaluate(tree[0][2], env)
                if result is not None:
                    print(to_text(result))
            else:
                run_block(tree, env)
        except TinyError as e:
            print("error: " + str(e))


def main():
    if len(sys.argv) < 2:
        repl()
        return
    with open(sys.argv[1], "r") as f:
        code = f.read()
    try:
        run(code, make_global_env())
    except TinyError as e:
        print("error: " + str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
