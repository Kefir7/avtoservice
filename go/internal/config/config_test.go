package config

import "testing"

func TestDashboardCredentials(t *testing.T) {
	t.Setenv("LAB4_PG_USER", "postgres")
	t.Setenv("LAB4_PG_DASHBOARD_USER", "")
	t.Setenv("LAB4_PG_DASHBOARD_PASSWORD", "")
	t.Setenv("LAB4_AMQP_DASHBOARD_PASSWORD", "test")
	if _, err := Load("missing"); err == nil {
		t.Fatal("missing password accepted")
	}
	t.Setenv("LAB4_PG_DASHBOARD_PASSWORD", "test")
	c, err := Load("missing")
	if err != nil || c.User != "lab4_dashboard" {
		t.Fatal("unexpected database role", err)
	}
}
