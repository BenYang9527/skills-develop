package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func source(t *testing.T, text string) string {
	t.Helper()
	file := filepath.Join(t.TempDir(), "sample.go")
	if err := os.WriteFile(file, []byte("package sample\n"+text), 0600); err != nil {
		t.Fatal(err)
	}
	return file
}

func TestDecisions(t *testing.T) {
	branch := "if a {x++};"
	for _, tc := range []struct{ body, want string }{
		{strings.Repeat(branch, 5), "32"},
		{strings.Repeat(branch, 6), "64"},
		{strings.Repeat("if a {return 1};", 6), "7"},
		{strings.Repeat(branch, 54), "18014398509481984"},
		{"if a && b {return 1};" + strings.Repeat(branch, 4), "33"},
		{"for _, v := range []bool{a,b} { if v {return x} };" + branch, "4"},
		{"switch x {case 1,2: x++};", "3"},
		{"if b {panic(x)};" + strings.Repeat(branch, 5), "33"},
	} {
		file := source(t, "func f(a,b bool) int {x:=0;"+tc.body+"return x}")
		r, err := scan([]string{file}, true)
		if err != nil || len(r.NPath) != 1 || r.NPath[0].Value != tc.want {
			t.Errorf("want %s from %s, got %+v (%v)", tc.want, tc.body, r, err)
		}
	}
}
func TestInlineArgumentsAndClosures(t *testing.T) {
	args := strings.Repeat("a && b,", 6)
	file := source(t, "func f(a,b bool) { sink("+args+"); g:=func(){if a{return}}; g() }")
	r, err := scan([]string{file}, true)
	if err != nil || r.Functions != 2 || r.NPath[0].Value != "64" || r.NPath[1].Value != "2" {
		t.Fatalf("%+v %v", r, err)
	}
}
func TestReportAndFailure(t *testing.T) {
	file := source(t, "func edge(a bool){"+strings.Repeat("if a {};", 5)+"}\nfunc high(a bool){"+strings.Repeat("if a {};", 6)+"}")
	r, err := scan([]string{file}, false)
	if err != nil || r.Functions != 2 || len(r.NPath) != 1 || r.NPath[0].Name != "high" || r.NPath[0].Value != "64" || !strings.HasSuffix(r.NPath[0].ID, "sample.go:3:1") {
		t.Fatalf("%+v %v", r, err)
	}
	for _, files := range [][]string{nil, {source(t, "type T int")}, {file, source(t, "func broken(")}, {"missing.go"}} {
		if _, err := scan(files, false); err == nil {
			t.Fatal("expected error", files)
		}
	}
}
