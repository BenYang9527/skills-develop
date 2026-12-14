// 在指定的手写 Go 源文件上估计每个函数的无环路径数。
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"math/big"
	"os"
	"path/filepath"

	"golang.org/x/tools/go/cfg"
)

const maxNPath = 32

type finding struct {
	ID    string `json:"id"`
	Name  string `json:"name"`
	Value string `json:"value"`
}
type report struct {
	Functions int       `json:"functions"`
	NPath     []finding `json:"npath"`
}

func add(a, b *big.Int) *big.Int { return new(big.Int).Add(a, b) }
func mul(a, b *big.Int) *big.Int { return new(big.Int).Mul(a, b) }

// 条件要区分真假出口。值表达式只计实际求值路线，例如 a && b 有两条求值路线、三个条件出口。
func condition(x ast.Expr) (yes, no, evaluations *big.Int) {
	switch e := x.(type) {
	case *ast.ParenExpr:
		return condition(e.X)
	case *ast.UnaryExpr:
		if e.Op == token.NOT {
			yes, no, paths := condition(e.X)
			return no, yes, paths
		}
	case *ast.BinaryExpr:
		if e.Op == token.LAND || e.Op == token.LOR {
			a, b, _ := condition(e.X)
			c, d, paths := condition(e.Y)
			if e.Op == token.LAND {
				return mul(a, c), add(b, mul(a, d)), add(b, mul(a, paths))
			}
			return add(a, mul(b, c)), mul(b, d), add(a, mul(b, paths))
		}
	}
	paths := evaluationsIn(x)
	return paths, paths, paths
}

// cfg 不展开参数、赋值和返回值内部的短路。闭包有独立的控制流图。
func evaluationsIn(node ast.Node) *big.Int {
	paths := big.NewInt(1)
	ast.Inspect(node, func(n ast.Node) bool {
		switch e := n.(type) {
		case *ast.FuncLit:
			return false
		case *ast.BinaryExpr:
			if e.Op == token.LAND || e.Op == token.LOR {
				_, _, factor := condition(e)
				paths.Mul(paths, factor)
				return false
			}
		}
		return true
	})
	return paths
}

func mayReturn(c *ast.CallExpr) bool {
	name, ok := c.Fun.(*ast.Ident)
	return !ok || name.Name != "panic" || name.Obj != nil
}

func paths(body *ast.BlockStmt) *big.Int {
	graph := cfg.New(body, mayReturn)
	seen := make(map[*cfg.Block]*big.Int)
	var count func(*cfg.Block) *big.Int
	count = func(b *cfg.Block) *big.Int {
		if v, ok := seen[b]; ok {
			// 再遇到当前栈上的块时已到循环回边，这条无环路径在此结束。
			if v == nil {
				return big.NewInt(1)
			}
			return v
		}
		seen[b] = nil
		nodes := b.Nodes
		result := big.NewInt(1)
		switch len(b.Succs) {
		case 1:
			result = count(b.Succs[0])
		case 2:
			yes, no := big.NewInt(1), big.NewInt(1)
			if len(nodes) > 0 {
				if test, ok := nodes[len(nodes)-1].(ast.Expr); ok {
					yes, no, _ = condition(test)
					nodes = nodes[:len(nodes)-1]
				}
			}
			result = add(mul(yes, count(b.Succs[0])), mul(no, count(b.Succs[1])))
		}
		for _, node := range nodes {
			result = mul(result, evaluationsIn(node))
		}
		seen[b] = result
		return result
	}
	return count(graph.Blocks[0])
}

func scan(files []string, all bool) (report, error) {
	result := report{NPath: []finding{}}
	set := token.NewFileSet()
	for _, path := range files {
		if filepath.Ext(path) != ".go" {
			return report{}, fmt.Errorf("需要 Go 源文件：%s", path)
		}
		file, err := parser.ParseFile(set, path, nil, 0)
		if err != nil {
			return report{}, err
		}
		ast.Inspect(file, func(n ast.Node) bool {
			var name string
			var body *ast.BlockStmt
			switch fn := n.(type) {
			case *ast.FuncDecl:
				name, body = fn.Name.Name, fn.Body
			case *ast.FuncLit:
				name, body = "<anonymous>", fn.Body
			}
			if body != nil {
				result.Functions++
				score := paths(body)
				if all || score.Cmp(big.NewInt(maxNPath)) > 0 {
					pos := set.PositionFor(n.Pos(), false)
					id := fmt.Sprintf("%s:%d:%d", filepath.ToSlash(filepath.Clean(path)), pos.Line, pos.Column)
					result.NPath = append(result.NPath, finding{id, name, score.String()})
				}
			}
			return true
		})
	}
	if result.Functions == 0 {
		return report{}, fmt.Errorf("没有可测函数")
	}
	return result, nil
}

func main() {
	all := flag.Bool("all", false, "输出全部函数")
	flag.Parse()
	result, err := scan(flag.Args(), *all)
	if err == nil {
		err = json.NewEncoder(os.Stdout).Encode(result)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
