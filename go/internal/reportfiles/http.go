package reportfiles

import (
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"regexp"
	"time"
)

const DownloadRoute = "GET /api/reports/{reportID}/download"

var reportID = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)

func Download(root *os.Root) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		id := r.PathValue("reportID")
		if !reportID.MatchString(id) {
			http.Error(w, "Некорректный номер отчёта", http.StatusBadRequest)
			return
		}
		name := "report-" + id + ".xlsx"
		file, err := root.Open(name)
		if err != nil {
			if os.IsNotExist(err) {
				http.Error(w, "Файл отчёта не найден", http.StatusNotFound)
				return
			}
			http.Error(w, "Файл отчёта недоступен", http.StatusInternalServerError)
			return
		}
		defer file.Close()
		info, err := file.Stat()
		if err != nil || !info.Mode().IsRegular() {
			http.Error(w, "Файл отчёта недоступен", http.StatusInternalServerError)
			return
		}

		w.Header().Set("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
		w.Header().Set("Content-Disposition", `attachment; filename="`+name+`"`)
		w.Header().Set("Cache-Control", "private, no-store")
		http.ServeContent(w, r, name, info.ModTime(), file)
	}
}

func Proxy(addr string) http.Handler {
	upstream := &url.URL{Scheme: "http", Host: addr}
	dialer := &net.Dialer{Timeout: 3 * time.Second}
	return &httputil.ReverseProxy{
		Rewrite: func(r *httputil.ProxyRequest) {
			r.SetURL(upstream)
		},
		Transport: &http.Transport{
			DialContext:           dialer.DialContext,
			ResponseHeaderTimeout: 5 * time.Second,
		},
		ErrorHandler: func(w http.ResponseWriter, _ *http.Request, _ error) {
			http.Error(w, "Сервис скачивания отчётов недоступен. Проверьте SSH-туннель.", http.StatusBadGateway)
		},
	}
}
