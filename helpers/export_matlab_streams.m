function export_matlab_streams(outdir, seeds, n)
%EXPORT_MATLAB_STREAMS Save MATLAB's randn/rand/randi streams for verifymeasured.
%   MATLAB's randn uses its own ziggurat code, which can't be recreated outside
%   MATLAB, so run this once in MATLAB and point verifymeasured at the folder:
%
%       export_matlab_streams('matlab_streams')
%       % then, in a terminal:
%       verifymeasured mydata.xlsx --streams-dir matlab_streams
%
%   seeds defaults to common seeds; n defaults to 20000 values per stream.
%   rng(0) is also what MATLAB uses at startup and after rng('default').

if nargin < 1, outdir = 'matlab_streams'; end
if nargin < 2
    seeds = [0 1 2 3 4 5 7 10 11 12 13 21 42 69 100 123 321 333 777 999 1000 ...
             1024 1234 1337 2020 2021 2022 2023 2024 2025 2026 3407 4321 9999 ...
             12345 31415 54321 123456];
end
if nargin < 3, n = 20000; end
if ~exist(outdir, 'dir'), mkdir(outdir); end

for s = seeds
    rng(s, 'twister');
    write_stream(fullfile(outdir, sprintf('matlab_randn__seed%d.csv', s)), randn(n, 1));
    % rand is already built into verifymeasured; randn is the one that needs MATLAB
end
fprintf('Wrote %d streams to %s\n', numel(seeds), outdir);
end

function write_stream(path, v)
fid = fopen(path, 'w');
fprintf(fid, '%.17g\n', v);
fclose(fid);
end
