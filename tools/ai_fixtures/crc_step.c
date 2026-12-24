/* baseline: 0 0 */
int crc_step(int crc, int bit)
{
    if ((crc ^ bit) & 1) {
        return (crc >> 1) ^ 0x8c;
    }
    return crc >> 1;
}
