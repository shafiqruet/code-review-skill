package app

import (
	"database/sql"
)

type Report struct {
	Rows []string
}

func BuildReport(db *sql.DB, ids []int) ([]string, error) {
	rows := []string{}
	for _, id := range ids {
		var title string
		if err := db.QueryRow("SELECT title FROM tabs WHERE id = ?", id).Scan(&title); err != nil {
			return nil, err
		}
		rows = append(rows, title)
	}
	return rows, nil
}
