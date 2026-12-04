"""stormy: guarded, reversible patching of 1010music Bento firmware images (bento1.bin).

Nothing here contains firmware. You give it your own original bento1.bin and bento2.bin; it checks them,
applies the patches of a mod, proves at build time that the result can be reverted byte for byte, and writes
the new bento1.bin next to an unchanged bento2.bin. The bootloader is never touched.
"""
__version__ = '0.1.0'
