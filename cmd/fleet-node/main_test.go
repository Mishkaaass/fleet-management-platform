package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestMemTotal(t *testing.T) {
	p := filepath.Join(t.TempDir(), "meminfo")
	if err := os.WriteFile(p, []byte("MemTotal: 2048 kB\n"), 0600); err != nil {
		t.Fatal(err)
	}
	n, e := memTotal(p)
	if e != nil || n != 2097152 {
		t.Fatalf("%d %v", n, e)
	}
	os.WriteFile(p, []byte("MemTotal: bad kB\n"), 0600)
	if _, e = memTotal(p); e == nil {
		t.Fatal("accepted malformed memory")
	}
}
func TestInventory(t *testing.T) {
	d, e := inventory()
	if e != nil || d["os"] != "linux" {
		t.Fatalf("%v %v", d, e)
	}
}
