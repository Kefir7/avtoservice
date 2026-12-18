package main

import (
	"flag"
	"log"
	"net"
	"net/http"
	"os"
	"time"

	"lab4.local/autoservice/internal/reportfiles"
)

func main() {
	port := flag.String("port", "9001", "локальный HTTP-порт")
	dir := flag.String("dir", "../output/reports", "каталог Excel-отчётов")
	flag.Parse()

	root, err := os.OpenRoot(*dir)
	if err != nil {
		log.Fatal(err)
	}
	defer root.Close()

	mux := http.NewServeMux()
	mux.HandleFunc(reportfiles.DownloadRoute, reportfiles.Download(root))
	server := &http.Server{
		Addr:              net.JoinHostPort("127.0.0.1", *port),
		Handler:           mux,
		ReadHeaderTimeout: 5 * time.Second,
		WriteTimeout:      time.Minute,
		IdleTimeout:       time.Minute,
	}
	log.Printf("Скачивание отчётов http://%s", server.Addr)
	log.Fatal(server.ListenAndServe())
}
