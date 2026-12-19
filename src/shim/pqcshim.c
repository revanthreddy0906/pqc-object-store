/* Binding shim for the factorial control (SoT v1.16, batch Q).
 *
 * liboqs-python makes four foreign calls per decapsulation (OQS_KEM_new, OQS_KEM_decaps,
 * OQS_MEM_cleanse, OQS_KEM_free), so in mode P1 the number of calls and the allocation of a KEM
 * object always change together. These functions let the two factors vary independently: the
 * object can be allocated inside ONE foreign call, and calls that do nothing can be added
 * without allocating. Both use the same OQS_KEM_decaps. */
#include <oqs/oqs.h>

/* One foreign call that also allocates, cleanses and frees, as the binding does in four. */
int pqc_decaps_alloc(const char *alg, uint8_t *secret, const uint8_t *ciphertext,
                     const uint8_t *private_key, uint8_t *scratch, size_t scratch_len) {
    OQS_KEM *kem = OQS_KEM_new(alg);
    if (kem == NULL) {
        return -1;
    }
    OQS_STATUS status = OQS_KEM_decaps(kem, secret, ciphertext, private_key);
    OQS_MEM_cleanse(scratch, scratch_len);
    OQS_KEM_free(kem);
    return status == OQS_SUCCESS ? 0 : 1;
}

/* A foreign call with no work: its cost is the crossing and the interpreter-lock handover. */
int pqc_nop(void) {
    return 0;
}
