// Package style checks the rules of CLAUDE.md that no tool checks: a comment in every file, type
// and function, with the blocks of what a function takes and gives, short functions, and at most
// 100 characters a line. It has only tests.
package style

import (
	"bufio"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"testing"
	"unicode/utf8"
)

const (
	maxFunctionLines = 40
	maxLineLength    = 100
	tabWidth         = 4
)

// goFiles looks for every file in Go of the module, and stops the test if there is none.
//
// Returns:
//
//	The paths, from the folder of this package.
func goFiles(t *testing.T) []string {
	t.Helper()
	var files []string
	err := filepath.WalkDir("../..", func(path string, _ fs.DirEntry, err error) error {
		if filepath.Ext(path) == ".go" {
			files = append(files, path)
		}
		return err
	})
	if err != nil || len(files) == 0 {
		t.Fatalf("no files: %v", err)
	}
	return files
}

// TestEveryFileFollowsTheRules looks at all of them, the tests included.
func TestEveryFileFollowsTheRules(t *testing.T) {
	t.Parallel()
	for _, path := range goFiles(t) {
		checkLines(t, path)
		files := token.NewFileSet()
		file, err := parser.ParseFile(files, path, nil, parser.ParseComments)
		if err != nil {
			t.Fatal(err)
		}
		if len(file.Comments) == 0 || file.Comments[0].Pos() > file.Package {
			t.Errorf("%s: no comment at the top", path)
		}
		for _, declaration := range file.Decls {
			checkDeclaration(t, files, declaration)
		}
	}
}

// checkLines looks for lines that are too long.
//
// Args:
//
//	path: The file.
func checkLines(t *testing.T, path string) {
	t.Helper()
	file, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	scanner := bufio.NewScanner(file)
	for number := 1; scanner.Scan(); number++ {
		line := strings.ReplaceAll(scanner.Text(), "\t", strings.Repeat(" ", tabWidth))
		if utf8.RuneCountInString(line) > maxLineLength {
			t.Errorf("%s:%d: more than %d characters", path, number, maxLineLength)
		}
	}
}

// checkDeclaration looks for a function or a type with a wrong comment or none, and for a long
// function.
//
// Args:
//
//	files: What turns a position of the declaration into a file and a line.
//	declaration: One of the top of a file.
func checkDeclaration(t *testing.T, files *token.FileSet, declaration ast.Decl) {
	t.Helper()
	start := files.Position(declaration.Pos())
	switch d := declaration.(type) {
	case *ast.FuncDecl:
		for _, problem := range commentProblems(d) {
			t.Errorf("%s: %s %s", start, d.Name.Name, problem)
		}
		if lines := files.Position(d.End()).Line - start.Line + 1; lines > maxFunctionLines {
			t.Errorf("%s: %s has %d lines", start, d.Name.Name, lines)
		}
	case *ast.GenDecl:
		for _, spec := range d.Specs {
			if s, ok := spec.(*ast.TypeSpec); ok && d.Doc == nil && s.Doc == nil {
				t.Errorf("%s: %s has no comment", start, s.Name.Name)
			}
		}
	}
}

var (
	// block is the title of a block, and what it has. gofmt puts an empty line after the title, and
	// a tab before each line of the content.
	block = regexp.MustCompile(`(?m)^(Args|Returns|Raises):\n\n((?:\t.*\n)+)`)
	// argument is the first line of one, and not the ones that go on with it.
	argument = regexp.MustCompile(`(?m)^\t(\w+): \S`)
)

// commentProblems compares the comment of a function with what it takes and gives.
//
// Args:
//
//	function: The function, with its comment.
//
// Returns:
//
//	What is wrong, in words, or nil. Only the names and the blocks are looked at: whether a
//	    sentence is true, only somebody who reads the code knows.
func commentProblems(function *ast.FuncDecl) []string {
	if function.Doc == nil {
		return []string{"has no comment"}
	}
	blocks := map[string]string{}
	for _, found := range block.FindAllStringSubmatch(function.Doc.Text(), -1) {
		blocks[found[1]] = found[2]
	}
	var problems, said []string
	for _, found := range argument.FindAllStringSubmatch(blocks["Args"], -1) {
		said = append(said, found[1])
	}
	if names := parameters(function.Type); !slices.Equal(said, names) {
		problems = append(problems, fmt.Sprintf("takes %q, and Args: has %q", names, said))
	}
	values, fails := results(function.Type)
	_, returns := blocks["Returns"]
	_, raises := blocks["Raises"]
	// A function that only makes an error for somebody else to give has it in Returns:.
	makes := fails && !values && returns && !raises
	if returns != values && !makes {
		problems = append(problems, fmt.Sprintf("gives a value (%v), and has Returns: (%v)",
			values, returns))
	}
	if raises != fails && !makes {
		problems = append(problems, fmt.Sprintf("gives an error (%v), and has Raises: (%v)",
			fails, raises))
	}
	return problems
}

// parameters lists what a function takes, but for the ones of testing and the ones that it does not
// use, which have no name.
//
// Args:
//
//	kind: The type of the function.
//
// Returns:
//
//	The names, in order, or nil.
func parameters(kind *ast.FuncType) []string {
	var names []string
	for _, field := range kind.Params.List {
		if isTesting(field.Type) {
			continue
		}
		for _, name := range field.Names {
			if name.Name != "_" {
				names = append(names, name.Name)
			}
		}
	}
	return names
}

// isTesting says whether a type is of the package testing, such as *testing.T and testing.TB.
//
// Args:
//
//	kind: The type, as it is written.
//
// Returns:
//
//	True if it is.
func isTesting(kind ast.Expr) bool {
	if pointer, ok := kind.(*ast.StarExpr); ok {
		kind = pointer.X
	}
	selector, ok := kind.(*ast.SelectorExpr)
	if !ok {
		return false
	}
	from, ok := selector.X.(*ast.Ident)
	return ok && from.Name == "testing"
}

// results says what a function gives.
//
// Args:
//
//	kind: The type of the function.
//
// Returns:
//
//	True if there is a value that is not an error.
//	True if there is an error.
func results(kind *ast.FuncType) (values, fails bool) {
	if kind.Results == nil {
		return false, false
	}
	for _, field := range kind.Results.List {
		if name, ok := field.Type.(*ast.Ident); ok && name.Name == "error" {
			fails = true
		} else {
			values = true
		}
	}
	return values, fails
}

// The pieces of the functions of TestWrongComments.
const (
	args     = "// Args:\n//\n//\ta: One.\n//\tb: Two,\n//\t    c: of them.\n"
	returns  = "// Returns:\n//\n//\tIt.\n"
	raises   = "// Raises:\n//\n//\tIt.\n"
	start    = "// f does it.\n//\n"
	function = "func f(t *testing.T, a, b int, _ bool) (int, error)"
)

// commented has functions whose comment is right, the same ones with a mistake, and how many
// problems each one has.
var commented = map[string]struct {
	source string
	wrong  int
}{
	"right":                {start + args + "//\n" + returns + "//\n" + raises + function, 0},
	"nothing to say":       {start + "func f(b *testing.B, _ int)", 0},
	"makes an error":       {start + returns + "func f() error", 0},
	"no comment":           {function, 1},
	"no Args":              {start + returns + "//\n" + raises + function, 1},
	"no Returns":           {start + args + "//\n" + raises + function, 1},
	"no Raises":            {start + args + "//\n" + returns + function, 1},
	"no block at all":      {start + function, 3},
	"an empty block":       {start + "// Returns:\nfunc f() int", 1},
	"a name is missing":    {start + args + "func f(a, b, c int)", 1},
	"a name too many":      {start + args + "func f(a int)", 1},
	"a name that changed":  {start + args + "func f(a, d int)", 1},
	"another order":        {start + args + "func f(b, a int)", 1},
	"Args of nothing":      {start + args + "func f()", 1},
	"Returns of nothing":   {start + returns + "func f()", 1},
	"Raises of nothing":    {start + raises + "func f()", 1},
	"an error in no block": {start + "func f() error", 1},
}

// TestWrongComments shows that each mistake in a comment is seen, and nothing else.
func TestWrongComments(t *testing.T) {
	t.Parallel()
	for name, c := range commented {
		file, err := parser.ParseFile(token.NewFileSet(), "", "package p\n\n"+c.source,
			parser.ParseComments)
		if err != nil {
			t.Fatal(err)
		}
		if problems := commentProblems(file.Decls[0].(*ast.FuncDecl)); len(problems) != c.wrong {
			t.Errorf("%s: %d problems, and not %d: %q", name, len(problems), c.wrong, problems)
		}
	}
}
