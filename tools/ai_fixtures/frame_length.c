/* baseline: 3 8 */
int frame_length(int pci, int size)
{
    int length = pci & 0x0f;
    if (length == 0) {
        return -1;
    }
    if (length > size - 1) {
        return -2;
    }
    return length;
}
