"""Where the original firmware images are: set BENTO_STOCK_OLD (1.6.1) and BENTO_STOCK_NEW (1.6.8)
to your own copies of the original bento1.bin. No default paths: nothing is assumed about your machine."""
import os,sys

def stock(var):
    p=os.environ.get(var)
    if not p:
        sys.exit(f'set {var} to the path of your own original bento1.bin '
                 '(BENTO_STOCK_OLD = 1.6.1, BENTO_STOCK_NEW = 1.6.8)')
    return p
