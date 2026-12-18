package database

import "context"

// RecentReports returns outbox payloads oldest first, for replay after a subscription gap.
func (s *Store) RecentReports(ctx context.Context) ([][]byte, error) {
	rows, err := s.Query(ctx, `SELECT payload FROM (
 SELECT payload, published_at, report_id FROM report_event_outbox
 WHERE published_at IS NOT NULL ORDER BY published_at DESC,report_id DESC LIMIT 100
 ) recent ORDER BY published_at,report_id`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var result [][]byte
	for rows.Next() {
		var payload []byte
		if err := rows.Scan(&payload); err != nil {
			return nil, err
		}
		result = append(result, payload)
	}
	return result, rows.Err()
}
