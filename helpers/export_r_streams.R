# Save R's rnorm/runif streams for verifymeasured.
# R seeds its Mersenne Twister in its own way and uses inversion for rnorm,
# so run this once in R and point verifymeasured at the folder:
#
#   Rscript helpers/export_r_streams.R r_streams
#   verifymeasured mydata.csv --streams-dir r_streams

args <- commandArgs(trailingOnly = TRUE)
outdir <- if (length(args) >= 1) args[1] else "r_streams"
n <- if (length(args) >= 2) as.integer(args[2]) else 20000L
seeds <- c(0, 1, 2, 3, 4, 5, 7, 10, 11, 12, 13, 21, 42, 69, 100, 123, 321, 333,
           777, 999, 1000, 1024, 1234, 1337, 2020, 2021, 2022, 2023, 2024, 2025,
           2026, 3407, 4321, 9999, 12345, 31415, 54321, 123456)
dir.create(outdir, showWarnings = FALSE)

for (s in seeds) {
  set.seed(s); writeLines(format(rnorm(n), digits = 17),
                          file.path(outdir, sprintf("r_rnorm__seed%d.csv", s)))
  set.seed(s); writeLines(format(runif(n), digits = 17),
                          file.path(outdir, sprintf("r_runif__seed%d.csv", s)))
}
cat("Wrote", 2 * length(seeds), "streams to", outdir, "\n")
