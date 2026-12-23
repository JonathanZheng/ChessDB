# Codec lessons

- Check optional hooks against None. A callable can be falsy and still be required for sealing.
- Validate SAN check and mate suffixes against the resulting position. Refresh the archive digest in malformed move tests so they reach the chess decoder.
- Check chunk widths independently of hashes and sequence numbers. Equal payloads can have different valid partitions with the same chunk count.
- Limit Brotli output during decompression. A post-decode length check alone permits excessive expansion before rejection.
- Retry short binary writes and fail if the destination stops making progress.
- Verify the CDB2 sequence fields and payload hash for standalone indexed records. A matching plaintext chunk hash can also belong to a larger stream.
- Check JSON path round trips before writing. Explicit surrogate pairs can collapse into a single scalar and collide with another name.
