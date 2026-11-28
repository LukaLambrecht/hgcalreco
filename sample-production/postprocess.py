# Do some post processing on produced samples.

# Nothing fancy, mainly just folder reshuffling.


import os
import sys
import glob
import argparse


if __name__=='__main__':

    # read command line args
    parser = argparse.ArgumentParser()
    parser.add_argument('-d', '--directory', required=True)
    args = parser.parse_args()

    # initialize production directory
    proddir = args.directory # just to use older argument convention
    # expected content: subdirectories named job{idx},
    # each of which has the job script, the cmsRun configs,
    # and the output file.

    # find job directories
    jobdirs = [jd for jd in os.listdir(proddir) if jd.startswith('job')]
    if len(jobdirs)==0:
        raise Exception('No job directories found under {proddir}')

    # copy all metadata from the first job to the top-level directory
    tocopy = sorted([f for f in os.listdir(os.path.join(proddir, jobdirs[0])) if not f.endswith('.root')])
    metadir = os.path.join(proddir, 'metadata')
    if not os.path.exists(metadir): os.makedirs(metadir)
    print('Copying metadata...')
    for f in tocopy:
        cmd = f'cp {os.path.join(proddir, "job0", f)} {metadir}'
        print('  ' + cmd)
        os.system(cmd)

    # move all output root files (the output of the last step of the chain) to the top-level directory
    stepfiles = glob.glob(os.path.join(proddir, jobdirs[0], 'step*.root'))
    if len(stepfiles)==0:
        raise Exception(f'No output files found in {os.path.join(proddir, jobdirs[0])}')
    laststep = max(stepfiles, key=lambda f: int(os.path.basename(f)[len('step'):-len('.root')]))
    output = sorted(glob.glob(os.path.join(proddir, 'job*', os.path.basename(laststep))))
    print(f'Moving output files ({os.path.basename(laststep)})...')
    for f in output:
        idx = int(f.split('/')[-2].replace('job', ''))
        new = os.path.join(proddir, f'file_{idx}.root')
        cmd = f'mv {f} {new}'
        print('  ' + cmd)
        os.system(cmd)

    print('Check the result. If everything looks fine, run the following command:')
    print(f'rm -r {os.path.join(proddir, "job*")}')
