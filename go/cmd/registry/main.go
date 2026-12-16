package main

import (
	"flag"
	"lab4.local/autoservice/internal/registry"
	"log"
	"net"
	"strconv"
)

func main() {
	host := flag.String("host", "127.0.0.1", "адрес TCP-сервера")
	port := flag.Int("port", 9000, "порт TCP-сервера")
	flag.Parse()
	r := registry.New()
	ln, err := net.Listen("tcp", net.JoinHostPort(*host, strconv.Itoa(*port)))
	if err != nil {
		log.Fatal(err)
	}
	log.Printf("Реестр %s", ln.Addr())
	for {
		c, err := ln.Accept()
		if err != nil {
			log.Fatal(err)
		}
		go registry.ServeConn(c, r.Reply)
	}
}
