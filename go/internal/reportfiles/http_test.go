package reportfiles

import (
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
)

func TestDownloadThroughProxy(t *testing.T) {
	const id = "04f31368-71eb-4096-adb0-1372ea0627bd"
	const fileName = "report-" + id + ".xlsx"
	const fileContents = "PK\x03\x04test Excel contents"
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, fileName), []byte(fileContents), 0600); err != nil {
		t.Fatal(err)
	}
	root, err := os.OpenRoot(dir)
	if err != nil {
		t.Fatal(err)
	}
	defer root.Close()
	files := http.NewServeMux()
	files.HandleFunc(DownloadRoute, Download(root))
	upstream := httptest.NewServer(files)
	defer upstream.Close()
	panel := http.NewServeMux()
	panel.Handle(DownloadRoute, Proxy(upstream.Listener.Addr().String()))

	for _, test := range []struct {
		id   string
		code int
	}{
		{id, http.StatusOK},
		{"e61bad5a-9f30-4e81-888a-dff026b47423", http.StatusNotFound},
		{"..%2Fsecret", http.StatusBadRequest},
	} {
		t.Run(test.id, func(t *testing.T) {
			request := httptest.NewRequest(http.MethodGet, "/api/reports/"+test.id+"/download", nil)
			response := httptest.NewRecorder()
			panel.ServeHTTP(response, request)
			if response.Code != test.code {
				t.Fatalf("status %d, expected %d", response.Code, test.code)
			}
			if test.code == http.StatusOK {
				if got := response.Body.String(); got != fileContents {
					t.Fatalf("unexpected file content: %q", got)
				}
				if got := response.Header().Get("Content-Disposition"); got != `attachment; filename="`+fileName+`"` {
					t.Fatalf("unexpected Content-Disposition: %q", got)
				}
			}
		})
	}
}
