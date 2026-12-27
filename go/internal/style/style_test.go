// Package style checks the rules of CLAUDE.md that no tool checks: a comment in every file, type
// and function, short functions, and at most 100 characters a line. It has only tests.
package style

import (
	"bufio"
	"go/ast"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"path/filepath"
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

// checkDeclaration looks for a function or a type with no comment, and for a long function.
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
		if d.Doc == nil {
			t.Errorf("%s: %s has no comment", start, d.Name.Name)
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
