import ast, sys, pathlib, collections, json

src = pathlib.Path("analyzers/edital_analyzer.py").read_text()
tree = ast.parse(src)
defs = collections.defaultdict(list)
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef):
        defs[node.name].append((node.lineno, node.end_lineno))
dupes = {k:v for k,v in defs.items() if len(v) > 1}
print(json.dumps(dupes, indent=2))