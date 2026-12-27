#pragma once
#include "bridge.h"

enum { BM_PART_ID = 43, BM_FILE_LIMIT = 6 * 1024 * 1024 };
bool bm_part_id(Bytes id, size_t length);
FILE *bm_attachment_open(Bytes id, bool create);
int32_t bm_attachment_remove(SLICE(id));
FILE *bm_chosen_file(SLICE(path), size_t *length);
bool bm_part_key(uint8_t out[32]);
int64_t bm_stage_file(SLICE(path), SLICE(id));

// A streaming body is a sequence of literal MIME regions and local file
// references built by Blood. File references never reach the provider.
struct Job;
uint8_t *bm_read_staged(struct Job *job, size_t *length);
bool bm_prepare_upload(struct Job *job);
size_t bm_upload_read(struct Job *job, uint8_t *destination, size_t capacity);
void bm_finish_upload(struct Job *job);
