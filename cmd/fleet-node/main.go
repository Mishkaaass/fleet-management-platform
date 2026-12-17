// fleet-node is a deliberately small, unprivileged Linux execution boundary.
// It accepts fixed actions, never shell commands or remotely supplied paths.
package main

import (
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"os"
	"runtime"
	"strconv"
	"strings"
	"syscall"
	"time"
)

func memTotal(path string) (uint64, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return 0, err
	}
	for _, l := range strings.Split(string(b), "\n") {
		f := strings.Fields(l)
		if len(f) == 3 && f[0] == "MemTotal:" && f[2] == "kB" {
			n, err := strconv.ParseUint(f[1], 10, 64)
			if err != nil || n > ^uint64(0)/1024 {
				return 0, fmt.Errorf("invalid memory total")
			}
			return n * 1024, nil
		}
	}
	return 0, fmt.Errorf("memory total unavailable")
}
func disk() (map[string]any, error) {
	var fs syscall.Statfs_t
	if err := syscall.Statfs("/", &fs); err != nil {
		return nil, err
	}
	return map[string]any{"total_bytes": fs.Blocks * uint64(fs.Bsize), "available_bytes": fs.Bavail * uint64(fs.Bsize)}, nil
}
func inventory() (map[string]any, error) {
	mem, err := memTotal("/proc/meminfo")
	if err != nil {
		return nil, err
	}
	d, err := disk()
	if err != nil {
		return nil, err
	}
	return map[string]any{"os": runtime.GOOS, "architecture": runtime.GOARCH, "logical_cpus": runtime.NumCPU(), "memory_bytes": mem, "root_disk": d}, nil
}

var releaseVersion = "" // set only by the local lab build

func serveDemo(path string, parentPID int) error {
	if parentPID <= 1 || os.Getppid() != parentPID {
		return fmt.Errorf("invalid demo worker parent")
	}
	go func() {
		ticker := time.NewTicker(250 * time.Millisecond)
		defer ticker.Stop()
		for range ticker.C {
			if os.Getppid() != parentPID {
				os.Exit(0)
			}
		}
	}()
	// The local agent creates a private directory and owns this socket and child.
	l, err := net.Listen("unix", path)
	if err != nil {
		return err
	}
	defer l.Close()
	if err = os.Chmod(path, 0600); err != nil {
		return err
	}
	profile := os.Getenv("FLEET_DEMO_PROFILE")
	if profile == "" {
		profile = "standard"
	}
	var timeout int
	var headers int
	switch profile {
	case "standard":
		timeout, headers = 2000, 4096
	case "responsive":
		timeout, headers = 1000, 2048
	case "conservative":
		timeout, headers = 4000, 8192
	default:
		return fmt.Errorf("invalid demo profile")
	}
	m := http.NewServeMux()
	m.HandleFunc("/config", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "GET" {
			w.WriteHeader(http.StatusMethodNotAllowed)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{"profile": profile, "read_timeout_ms": timeout, "write_timeout_ms": timeout, "max_header_bytes": headers})
	})
	m.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "GET" {
			w.WriteHeader(http.StatusMethodNotAllowed)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		if releaseVersion == "bad" {
			w.WriteHeader(http.StatusServiceUnavailable)
			_ = json.NewEncoder(w).Encode(map[string]string{"status": "unhealthy", "version": releaseVersion})
		} else if releaseVersion != "" {
			_ = json.NewEncoder(w).Encode(map[string]string{"status": "healthy", "version": releaseVersion})
		} else {
			fmt.Fprintln(w, `{"status":"healthy"}`)
		}
	})
	s := &http.Server{Handler: m, ReadHeaderTimeout: time.Second, ReadTimeout: time.Duration(timeout) * time.Millisecond, WriteTimeout: time.Duration(timeout) * time.Millisecond, IdleTimeout: 2 * time.Second, MaxHeaderBytes: headers}
	return s.Serve(l)
}
func main() {
	if len(os.Args) == 4 && os.Args[1] == "demo-service" {
		parent, err := strconv.Atoi(os.Args[3])
		if err != nil {
			fmt.Fprintln(os.Stderr, "invalid demo worker parent")
			os.Exit(2)
		}
		if err := serveDemo(os.Args[2], parent); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "usage: fleet-node inventory|disk")
		os.Exit(2)
	}
	var v map[string]any
	var err error
	switch os.Args[1] {
	case "inventory":
		v, err = inventory()
	case "disk":
		v, err = disk()
	default:
		fmt.Fprintln(os.Stderr, "action denied")
		os.Exit(2)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if err = json.NewEncoder(os.Stdout).Encode(v); err != nil {
		os.Exit(1)
	}
}
