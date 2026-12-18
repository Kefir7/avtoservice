package config

import (
	"errors"
	"github.com/joho/godotenv"
	"net"
	"os"
)

type Dashboard struct {
	Registry                                                          string
	ReportFiles                                                       string
	HTTP, PG, User, Password, Database, Broker, VHost, BrokerPassword string
}

func value(key, fallback string) string {
	if v := os.Getenv("LAB4_" + key); v != "" {
		return v
	}
	return fallback
}

func Load(path string) (Dashboard, error) {
	if err := godotenv.Load(path); err != nil && !errors.Is(err, os.ErrNotExist) {
		return Dashboard{}, err
	}
	host := value("BIND_IP", "127.0.0.1")
	c := Dashboard{
		Registry:    net.JoinHostPort(value("REGISTRY_HOST", "127.0.0.1"), value("REGISTRY_PORT", "9000")),
		ReportFiles: net.JoinHostPort("127.0.0.1", value("REPORT_FILES_PORT", "9001")),
		HTTP:        value("DASHBOARD_ADDR", "127.0.0.1:8080"),
		PG:          net.JoinHostPort(value("PG_HOST", host), value("PG_PORT", "15432")),
		User:        value("PG_DASHBOARD_USER", "lab4_dashboard"), Password: value("PG_DASHBOARD_PASSWORD", ""),
		Database: value("PG_DBNAME", "avtoservice_lab4"),
		Broker:   net.JoinHostPort(value("AMQP_HOST", host), value("AMQP_PORT", "15673")),
		VHost:    value("AMQP_VHOST", "lab4"), BrokerPassword: value("AMQP_DASHBOARD_PASSWORD", ""),
	}
	if c.Password == "" || c.BrokerPassword == "" {
		return c, errors.New("задайте LAB4_PG_DASHBOARD_PASSWORD и LAB4_AMQP_DASHBOARD_PASSWORD")
	}
	return c, nil
}
