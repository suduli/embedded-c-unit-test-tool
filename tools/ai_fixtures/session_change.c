/* baseline: 1 1 */
int session_change(int session, int request)
{
    switch (request) {
    case 1:
        return 1;
    case 2:
        return session == 3 ? -1 : 2;
    case 3:
        return 3;
    default:
        return -1;
    }
}
