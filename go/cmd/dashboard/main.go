package main

import (
	"context"
	"flag"
	"lab4.local/autoservice/internal/config"
	"lab4.local/autoservice/internal/dashboard"
	"lab4.local/autoservice/internal/database"
	"lab4.local/autoservice/internal/rabbitmq"
	"lab4.local/autoservice/internal/reportfiles"
	"lab4.local/autoservice/web"
	"log"
	"net/http"
	"time"
)

func main() {
	env := flag.String("env", "../.env", "файл настроек")
	sql := flag.String("sql", "../db/dashboard_orders.sql", "SQL для панели")
	flag.Parse()
	c, err := config.Load(*env)
	if err != nil {
		log.Fatal(err)
	}
	ctx := context.Background()
	db, err := database.Open(ctx, c, *sql)
	if err != nil {
		log.Fatal(err)
	}
	defer db.Close()
	mux := dashboard.Routes(db)
	mux.HandleFunc("GET /api/system", dashboard.Monitor(ctx, c.Registry))
	mux.Handle(reportfiles.DownloadRoute, reportfiles.Proxy(c.ReportFiles))
	live := &dashboard.Live{DB: db}
	mux.Handle("GET /ws", live)
	go func() {
		for {
			err := rabbitmq.Consume(ctx, c, live.Handle)
			live.Offline()
			log.Printf("Обновления недоступны (%v), повтор через 3 с", err)
			time.Sleep(3 * time.Second)
		}
	}()
	mux.Handle("GET /", http.FileServer(http.FS(web.Assets)))
	server := http.Server{Addr: c.HTTP, Handler: mux, ReadHeaderTimeout: 5 * time.Second, WriteTimeout: 15 * time.Second, IdleTimeout: time.Minute}
	log.Printf("Панель http://%s", c.HTTP)
	log.Fatal(server.ListenAndServe())
}
