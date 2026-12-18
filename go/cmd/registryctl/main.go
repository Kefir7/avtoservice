package main

import (
	"flag"
	"fmt"
	"log"

	"lab4.local/autoservice/internal/registry"
)

func main() {
	path := flag.String("config", "../run/registry.json", "файл работающего Go-реестра")
	flag.Usage = func() {
		fmt.Fprintln(flag.CommandLine.Output(), "registryctl [-config путь] ingest|worker ID on|off\nregistryctl [-config путь] report_interval секунды")
	}
	flag.Parse()
	version, err := registry.Change(*path, flag.Args())
	if err != nil {
		flag.Usage()
		log.Fatal(err)
	}
	fmt.Printf("Настройки сохранены, версия %d\n", version)
}
