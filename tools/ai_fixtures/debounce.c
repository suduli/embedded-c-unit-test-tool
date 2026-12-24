/* baseline: 0 0 */
int debounce(int count, int level)
{
    if (level) {
        if (count < 4) {
            count++;
        }
    } else if (count > 0) {
        count--;
    }
    return count;
}
