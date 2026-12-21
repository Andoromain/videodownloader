package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

const (
	aria2Port     = 6800
	aria2Secret   = ""
	backendPort   = 8080
	downloadDir   = "./downloads"
	aria2Binary   = "aria2c"
	rpcEndpoint   = "http://127.0.0.1:6800/jsonrpc"
)

type RPCRequest struct {
	JSONRPC string        `json:"jsonrpc"`
	ID      int           `json:"id"`
	Method  string        `json:"method"`
	Params  []interface{} `json:"params"`
}

type RPCResponse struct {
	JSONRPC string          `json:"jsonrpc"`
	ID      int           `json:"id"`
	Result  json.RawMessage `json:"result,omitempty"`
	Error   *RPCError     `json:"error,omitempty"`
}

type RPCError struct {
	Code    int    `json:"code"`
	Message string `json:"message"`
}

type Download struct {
	GID       string `json:"gid"`
	Status    string `json:"status"`
	TotalLength string `json:"totalLength"`
	CompletedLength string `json:"completedLength"`
	DownloadSpeed string `json:"downloadSpeed"`
	UploadSpeed   string `json:"uploadSpeed"`
	Files       []struct {
		Path   string `json:"path"`
		Length string `json:"length"`
		URI    []string `json:"uri"`
	} `json:"files"`
}

var (
	aria2Cmd    *exec.Cmd
	aria2Started bool
	mu            sync.Mutex
	nextRPCID    int
)

func aria2Call(method string, params ...interface{}) (json.RawMessage, error) {
	mu.Lock()
	nextRPCID++
	id := nextRPCID
	mu.Unlock()

	req := RPCRequest{
		JSONRPC: "2.0",
		ID:      id,
		Method:  method,
		Params:  params,
	}
	body, _ := json.Marshal(req)

	httpReq, err := http.NewRequest("POST", rpcEndpoint, strings.NewReader(string(body)))
	if err != nil {
		return nil, err
	}
	httpReq.Header.Set("Content-Type", "application/json")

	client := &http.Client{Timeout: 10 * time.Second}
	resp, err := client.Do(httpReq)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	respBody, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}

	var rpcResp RPCResponse
	if err := json.Unmarshal(respBody, &rpcResp); err != nil {
		return nil, err
	}
	if rpcResp.Error != nil {
		return nil, fmt.Errorf("aria2 error: %s", rpcResp.Error.Message)
	}
	return rpcResp.Result, nil
}

func ensureAria2Running() {
	// Check if aria2 RPC is already reachable
	conn, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", aria2Port), 500*time.Millisecond)
	if err == nil {
		conn.Close()
		log.Println("aria2c already reachable on RPC port")
		return
	}

	log.Println("Starting aria2c...")
	os.MkdirAll(downloadDir, 0755)

	args := []string{
		"--enable-rpc",
		"--rpc-listen-all=false",
		"--rpc-listen-port=" + fmt.Sprintf("%d", aria2Port),
		"--dir=" + downloadDir,
		"--continue=true",
		"--max-connection-per-server=16",
		"--split=16",
		"--min-split-size=1M",
	}
	if aria2Secret != "" {
		args = append(args, "--rpc-secret="+aria2Secret)
	}

	aria2Cmd = exec.Command(aria2Binary, args...)
	aria2Cmd.Stdout = os.Stdout
	aria2Cmd.Stderr = os.Stderr
	if err := aria2Cmd.Start(); err != nil {
		log.Printf("Warning: could not start aria2c: %v (is it installed?)", err)
		return
	}
	aria2Started = true

	// Wait a bit for RPC to be ready
	for i := 0; i < 10; i++ {
		time.Sleep(500 * time.Millisecond)
		conn, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", aria2Port), 300*time.Millisecond)
		if err == nil {
			conn.Close()
			log.Println("aria2c started and RPC ready")
			return
		}
	}
	log.Println("aria2c started but RPC port not yet reachable")
}

// API Handlers

type addDownloadRequest struct {
	URLs  []string `json:"urls"`
	Dir   string   `json:"dir,omitempty"`
	Out   string   `json:"out,omitempty"`
}

func handleAddDownload(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	var req addDownloadRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, err.Error(), http.StatusBadRequest)
		return
	}
	if len(req.URLs) == 0 {
		http.Error(w, "urls required", http.StatusBadRequest)
		return
	}

	options := map[string]interface{}{}
	if req.Dir != "" {
		options["dir"] = req.Dir
	}
	if req.Out != "" {
		options["out"] = req.Out
	}

	params := []interface{}{req.URLs}
	if len(options) > 0 {
		params = append(params, options)
	}

	result, err := aria2Call("aria2.addUri", params...)
	if err != nil {
		http.Error(w, err.Error(), http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]interface{}{
		"ok":    true,
		"gid":   string(result),
		"dir":   downloadDir,
	})
}

type downloadList struct {
	Active   []Download `json:"active"`
	Waiting  []Download `json:"waiting"`
	Stopped  []Download `json:"stopped"`
}

func handleListDownloads(w http.ResponseWriter, r *http.Request) {
	activeRaw, _ := aria2Call("aria2.tellActive", 0, 100, []string{"gid","status","totalLength","completedLength","downloadSpeed","uploadSpeed","files"})
	waitingRaw, _ := aria2Call("aria2.tellWaiting", 0, 100, []string{"gid","status","totalLength","completedLength","downloadSpeed","uploadSpeed","files"})
	stoppedRaw, _ := aria2Call("aria2.tellStopped", 0, 50, []string{"gid","status","totalLength","completedLength","downloadSpeed","uploadSpeed","files"})

	var active, waiting, stopped []Download
	json.Unmarshal(activeRaw, &active)
	json.Unmarshal(waitingRaw, &waiting)
	json.Unmarshal(stoppedRaw, &stopped)

	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(downloadList{
		Active:  active,
		Waiting: waiting,
		Stopped: stopped,
	})
}

func handleAction(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	gid := strings.TrimPrefix(r.URL.Path, "/api/download/")
	action := r.URL.Query().Get("action")

	var method string
	switch action {
	case "pause":
		method = "aria2.pause"
	case "resume", "start":
		method = "aria2.unpause"
	case "remove":
		method = "aria2.remove"
	case "purge":
		method = "aria2.purge"
	default:
		http.Error(w, "unknown action", http.StatusBadRequest)
		return
	}

	_, err := aria2Call(method, gid)
	if err != nil {
		http.Error(w, err.Error(), http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]string{"ok": "true", "gid": gid})
}

func handleVersion(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]string{
		"name":    "VideoDownloader Backend",
		"version": "0.1.0",
		"backend": "aria2c RPC",
	})
}

func middleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Access-Control-Allow-Origin", "*")
		w.Header().Set("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
		w.Header().Set("Access-Control-Allow-Headers", "Content-Type")
		if r.Method == http.MethodOptions {
			w.WriteHeader(http.StatusOK)
			return
		}
		next.ServeHTTP(w, r)
	})
}

func main() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)

	os.MkdirAll(downloadDir, 0755)
	ensureAria2Running()

	if aria2Started && aria2Cmd != nil {
		defer aria2Cmd.Process.Kill()
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/api/version", handleVersion)
	mux.HandleFunc("/api/download", handleAddDownload)
	mux.HandleFunc("/api/downloads", handleListDownloads)
	mux.HandleFunc("/api/download/", handleAction)

	// Serve frontend static files
	fs := http.FileServer(http.Dir("../frontend"))
	mux.Handle("/", fs)

	addr := fmt.Sprintf(":%d", backendPort)
	log.Printf("Backend listening on http://localhost%s", addr)
	log.Printf("Downloads directory: %s", downloadDir)
	if err := http.ListenAndServe(addr, middleware(mux)); err != nil {
		log.Fatal(err)
	}
}
