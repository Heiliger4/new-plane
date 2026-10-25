import { Document, Page, StyleSheet, Text, View } from "@react-pdf/renderer";
// services
import type { TActivityExportRows } from "@/services/activity-log.service";

// the columns that fit a landscape page, with their share of the width
const PDF_COLUMNS: { name: string; width: string }[] = [
  { name: "Date", width: "8%" },
  { name: "Time", width: "6%" },
  { name: "Person", width: "11%" },
  { name: "Action", width: "8%" },
  { name: "What", width: "8%" },
  { name: "Item", width: "18%" },
  { name: "Project", width: "10%" },
  { name: "Details", width: "23%" },
  { name: "IP address", width: "8%" },
];

const MAROON = "#7a1f2b";

const styles = StyleSheet.create({
  page: { paddingVertical: 28, paddingHorizontal: 24, fontSize: 7, fontFamily: "Helvetica", color: "#1f1416" },
  header: { marginBottom: 12, borderBottomWidth: 2, borderBottomColor: MAROON, paddingBottom: 8 },
  brand: { fontSize: 8, letterSpacing: 2, color: MAROON, fontFamily: "Helvetica-Bold" },
  title: { fontSize: 16, fontFamily: "Helvetica-Bold", marginTop: 2 },
  subtitle: { fontSize: 8, color: "#6b5b5e", marginTop: 3 },
  row: { flexDirection: "row", borderBottomWidth: 0.5, borderBottomColor: "#e6dcdd", paddingVertical: 3 },
  headRow: { flexDirection: "row", backgroundColor: MAROON, color: "#ffffff", paddingVertical: 4 },
  zebra: { backgroundColor: "#faf5f5" },
  cell: { paddingHorizontal: 3 },
  headCell: { paddingHorizontal: 3, fontFamily: "Helvetica-Bold" },
  footer: {
    position: "absolute",
    bottom: 14,
    left: 24,
    right: 24,
    flexDirection: "row",
    justifyContent: "space-between",
    color: "#8a7a7d",
    fontSize: 7,
  },
  empty: { marginTop: 24, textAlign: "center", color: "#6b5b5e", fontSize: 10 },
});

type Props = {
  data: TActivityExportRows;
  workspaceName: string;
  period: string;
  filters: string;
};

/** The activity log as a printable report: a branded header, then one table row per change. */
export function ActivityLogPDF(props: Props) {
  const { data, workspaceName, period, filters } = props;
  const indexes = PDF_COLUMNS.map((column) => data.columns.indexOf(column.name));
  const generated = new Date().toLocaleString();

  return (
    <Document title={`${workspaceName} activity log`} author="Eaglelion">
      <Page size="A4" orientation="landscape" style={styles.page}>
        <View style={styles.header} fixed>
          <Text style={styles.brand}>EAGLELION SYSTEM GROUP</Text>
          <Text style={styles.title}>Activity log · {workspaceName}</Text>
          <Text style={styles.subtitle}>
            {period} · {data.rows.length} {data.rows.length === 1 ? "change" : "changes"}
            {filters ? ` · ${filters}` : ""} · times in {data.timezone}
          </Text>
        </View>
        <View style={styles.headRow} fixed>
          {PDF_COLUMNS.map((column) => (
            <Text key={column.name} style={[styles.headCell, { width: column.width }]}>
              {column.name}
            </Text>
          ))}
        </View>
        {data.rows.length === 0 && <Text style={styles.empty}>Nothing was recorded for this period.</Text>}
        {data.rows.map((row, rowIndex) => (
          // oxlint-disable-next-line react/no-array-index-key -- a one-off document, rendered once and never reordered
          <View key={rowIndex} style={rowIndex % 2 ? [styles.row, styles.zebra] : styles.row} wrap={false}>
            {PDF_COLUMNS.map((column, columnIndex) => (
              <Text key={column.name} style={[styles.cell, { width: column.width }]}>
                {indexes[columnIndex] >= 0 ? row[indexes[columnIndex]] : ""}
              </Text>
            ))}
          </View>
        ))}
        <View style={styles.footer} fixed>
          <Text>Generated {generated}</Text>
          <Text render={({ pageNumber, totalPages }) => `Page ${pageNumber} of ${totalPages}`} />
        </View>
      </Page>
    </Document>
  );
}
