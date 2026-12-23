# Codec lessons

- Check optional hooks against None. A callable can be falsy and still be required for sealing.
- Validate SAN check and mate suffixes against the resulting position. Refresh the archive digest in malformed move tests so they reach the chess decoder.
- Check chunk widths independently of hashes and sequence numbers. Equal payloads can have different valid partitions with the same chunk count.
- Limit Brotli output during decompression. A post-decode length check alone permits excessive expansion before rejection.
