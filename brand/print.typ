// How a note's PDF sets its text. Each note's `typst` format includes this in its header.
//
// Text is set ragged, as on the page, and never stretched to fill a line or broken with a hyphen.
// Quarto's template justifies everything, and a list item or a table cell is no paragraph, so each
// gets its own rule.
#show par: set par(justify: false)
#show list: set par(justify: false)
#show enum: set par(justify: false)
#show table.cell: set par(justify: false)
