package app

func BuildReport(ids []int) []string {
	rows := []string{}
	for i := 0; i < len(ids); i++ {
		if ids[i] > 0 {
			rows = append(rows, "tab")
		}
	}
	return rows
}
